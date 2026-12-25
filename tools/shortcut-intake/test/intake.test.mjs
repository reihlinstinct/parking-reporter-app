import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { Intake, confirmationLines } from '../src/intake.mjs';
import { SQLiteCandidateStore } from '../src/sqlite.mjs';
import { producerRoutes } from '../src/routes.mjs';

const id = '610c4478-e2cd-4fb9-a0c9-be211e11c52f';
const sha = data => createHash('sha256').update(data).digest('hex');
const x = new Uint8Array([255, 216, ...new TextEncoder().encode('Synthetic one')]);
const y = new Uint8Array([255, 216, ...new TextEncoder().encode('Synthetic two')]);
const addr = { CaseStreetCode: '1010', CaseStreetName: 'Synthetic Street', CaseHouseNumber: '5',
  CoordinateX: 221000, CoordinateY: 623000 };
const photo = data => ({ address: addr, bytes: data.length, sha256: sha(data), mediaType: 'image/jpeg', source: 'manual' });
const envelope = data => ({ schemaVersion: 1, photos: data.map(photo) });
const path = `/v1/batches/${id}`;
const req = (verb, suffix = '', body, type, principal = 'A') => new Request('https://local.invalid' + path + suffix,
  { method: verb, headers: { authorization: principal, ...(type ? { 'Content-Type': type } : {}) }, body });
const start = (files, principal) => req('PUT', '', JSON.stringify(envelope(files)), 'application/json', principal);
const send = (i, data) => req('PUT', `/originals/${i}`, data, 'application/octet-stream');

async function setup() {
  const db = new DatabaseSync(':memory:');
  const storage = { sql: { exec(sql, ...params) {
    const stmt = db.prepare(sql);
    if (/^SELECT\s/i.test(sql)) return stmt.all(...params);
    stmt.run(...params);
    return [];
  } }, transactionSync(fn) {
    db.exec('BEGIN IMMEDIATE');
    try { const result = fn(); db.exec('COMMIT'); return result; }
    catch (err) { db.exec('ROLLBACK'); throw err; }
  } };
  let time = 1_000_000;
  const key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  const store = new SQLiteCandidateStore(storage, '77', () => time);
  const queue = new Intake(store, key);
  const api = producerRoutes({ sessionFor: async request => {
    const principal = request.headers.get('Authorization');
    const all = ['enqueue', 'own-batch-status'];
    if (principal === 'A') return { owner: '77', scopes: all };
    if (principal === 'B') return { owner: '88', scopes: all };
    if (principal === 'R') return { owner: '77', scopes: ['own-batch-status'] };
    return null;
  }, intakeFor: async () => queue });
  return { api, db, key, move: delta => { time += delta; } };
}

async function call(api, request, code, body) {
  const r = await api(request); assert.equal(r.status, code); assert.equal(r.headers.get('Cache-Control'), 'no-store');
  const out = await r.json(); if (body) assert.deepEqual(out, body); return out;
}

test('no default authorization or access to another reporter’s candidate; scope separates reads', async () => {
  await call(producerRoutes(), start([x]), 403, { error: 'ACCESS_DENIED' });
  const { api } = await setup();
  await call(api, start([x], 'R'), 403);
  await call(api, start([x]), 200);
  await call(api, req('GET', '', undefined, undefined, 'B'), 404, { error: 'BATCH_NOT_FOUND' });
  await call(api, req('GET', '', undefined, undefined, 'R'), 200, { status: 'uploading', batchId: id, reportCount: 1 });
});

test('identical and simultaneous candidate retries preserve ciphertext; conflicts cannot overwrite', async () => {
  const { api, db } = await setup();
  const responses = await Promise.all([start([x]), start([x])].map(r => call(api, r, 200)));
  assert.deepEqual(responses[0], responses[1]);
  const original = db.prepare('SELECT envelope FROM batches').get().envelope;
  await call(api, start([y]), 409, { error: 'BATCH_CONFLICT' });
  await call(api, start([x]), 200);
  assert.deepEqual(db.prepare('SELECT envelope FROM batches').get().envelope, original);
  assert.doesNotMatch(Buffer.from(original).toString(), /Synthetic Street/);
});

test('completion is durable only after matching every original; retries never create another row', async () => {
  const { api, db } = await setup();
  await call(api, start([y, x]), 200);
  await call(api, send(0, x), 409, { error: 'ORIGINAL_MISMATCH' });
  await call(api, send(1, x), 200);
  const before = db.prepare('SELECT envelope FROM encrypted_parts WHERE idx=1').get().envelope;
  await call(api, send(1, x), 200);
  assert.deepEqual(db.prepare('SELECT envelope FROM encrypted_parts WHERE idx=1').get().envelope, before);
  await call(api, req('POST', '/complete'), 409, { error: 'ORIGINALS_MISSING' });
  await call(api, send(0, y), 200);
  const queued = { status: 'queued', batchId: id, reportCount: 2 };
  await Promise.all([req('POST', '/complete'), req('POST', '/complete')].map(r => call(api, r, 202, queued)));
  await call(api, req('GET'), 202, queued);
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM batches').get().n, 1);
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM encrypted_parts').get().n, 2);
});

test('encrypted manifest and raw photo bytes bind to the exact owner and batch slot', async () => {
  const { api, db, key } = await setup();
  await call(api, start([x]), 200); await call(api, send(0, x), 200);
  const encrypted = db.prepare('SELECT envelope FROM encrypted_parts').get().envelope;
  const params = owner => ({ name: 'AES-GCM', iv: encrypted.slice(0, 12),
    additionalData: new TextEncoder().encode(`parking-intake-v1/${owner}/${id}/original/0/0`) });
  assert.deepEqual(new Uint8Array(await crypto.subtle.decrypt(params('77'), key, encrypted.slice(12))), x);
  await assert.rejects(crypto.subtle.decrypt(params('88'), key, encrypted.slice(12)));
});

test('invalid types and over-size bodies fail before durable receipt or photo storage', async () => {
  const { api, db } = await setup();
  await call(api, req('PUT', '', ' '.repeat(32769), 'application/json'), 413);
  await call(api, start([]), 400);
  await call(api, start([x, x]), 400);
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM batches').get().n, 0);
  const mislabeled = new Uint8Array([0, 1, 2, 3]);
  await call(api, start([mislabeled]), 200);
  await call(api, send(0, mislabeled), 415, { error: 'UNSUPPORTED_ORIGINAL' });
  db.exec('DELETE FROM originals; DELETE FROM batches;');
  await call(api, start([x]), 200);
  await call(api, send(0, new Uint8Array(200)), 413);
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM encrypted_parts').get().n, 0);
});

test('upload expires without clearing candidate identity and queued status stays stable', async () => {
  const { api, move } = await setup();
  await call(api, start([x]), 200);
  move(25 * 3600_000);
  await call(api, start([x]), 410);
  await call(api, start([y]), 409);
  await call(api, send(0, x), 410);
  await call(api, req('POST', '/complete'), 410);
});

test('confirmation exposes only exact verified municipal numbers or the agreed Hebrew text', () => {
  assert.deepEqual(confirmationLines([{ caseNumber: '2099-0123456', internal: 'never shown' },
    { caseNumber: null }, { caseNumber: '2099-0123457' }], 3), ['2099-0123456', 'טרם הוקצה', '2099-0123457']);
  assert.deepEqual(confirmationLines([{ caseNumber: null }], 1), ['טרם הוקצה']);
  assert.throws(() => confirmationLines([{ caseNumber: 'MUNI-1' }], 1), /RESULT_NOT_CONFIRMED/);
  assert.throws(() => confirmationLines([{ caseNumber: null }], 2), /RESULT_NOT_CONFIRMED/);
  assert.throws(() => confirmationLines(null, 1), /RESULT_NOT_CONFIRMED/);
});

test('a normal file upload is split into bounded encrypted server storage fragments', async () => {
  const { api, db } = await setup();
  const large = new Uint8Array(512 * 1024 + 9);
  large.fill(23);
  large.set([255, 216]);
  await call(api, start([large]), 200);
  await call(api, send(0, large), 200);
  const rows = db.prepare('SELECT length(envelope) AS n FROM encrypted_parts ORDER BY part').all();
  assert.deepEqual(rows.map(row => row.n), [512 * 1024 + 28, 9 + 28]);
  await call(api, req('POST', '/complete'), 202);
});

test('database capacity refuses a ninth candidate and leaves the original records intact', async () => {
  const { api, db } = await setup();
  const add = index => new Request(`https://local.invalid/v1/batches/610c4478-e2cd-4fb9-a0c9-be211e11c52${index}`,
    { method: 'PUT', headers: { authorization: 'A', 'Content-Type': 'application/json' },
      body: JSON.stringify(envelope([x])) });
  for (let i = 0; i < 8; i++) await call(api, add(i), 200);
  await call(api, add(8), 429, { error: 'QUEUE_FULL' });
  await call(api, add(0), 200);
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM batches').get().n, 8);
});
