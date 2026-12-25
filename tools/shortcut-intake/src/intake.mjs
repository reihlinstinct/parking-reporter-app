// Inactive producer-side intake. No city API, dispatch, shared archive key,
// reporter secrets, staff session issuance or production route in this module.
// The host must authenticate first, then select an owner-bound private store.
const CHUNK_BYTES = 512 * 1024;
const MAX_BATCH_BYTES = 32 * 1024 * 1024;
const MAX_PHOTO_BYTES = 8 * 1024 * 1024;
const MAX_PHOTOS = 20;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const HEX = /^[0-9a-f]{64}$/;
const CASE_NUMBER = /^[0-9]{4}-[0-9]{7}$/;
const encoder = new TextEncoder();
const decoder = new TextDecoder('utf-8', { fatal: true });

export class IntakeError extends Error {
  constructor(status, code) { super(code); this.status = status; }
}
function require(condition, status, code) {
  if (!condition) throw new IntakeError(status, code);
}
const keys = (value, names) => value && typeof value === 'object' && !Array.isArray(value) &&
  Object.keys(value).sort().join(',') === names;
const plain = (value, max) => typeof value === 'string' && value.length > 0 &&
  value.length <= max && value.trim() === value && !/[\u0000-\u001f\u007f]/u.test(value);
const sha = async data => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', data)),
  n => n.toString(16).padStart(2, '0')).join('');

function prepareManifest(input) {
  require(keys(input, 'photos,schemaVersion') && input.schemaVersion === 1 && Array.isArray(input.photos) &&
    input.photos.length >= 1 && input.photos.length <= MAX_PHOTOS, 400, 'INVALID_MANIFEST');
  let size = 0;
  const distinct = new Set();
  const photos = input.photos.map(p => {
    require(keys(p, 'address,bytes,mediaType,sha256,source') && Number.isInteger(p.bytes) &&
      p.bytes >= 1 && p.bytes <= MAX_PHOTO_BYTES && HEX.test(p.sha256) && typeof p.sha256 === 'string' &&
      !distinct.has(p.sha256) && ['image/jpeg', 'image/png'].includes(p.mediaType) &&
      ['photo_gps', 'current_phone_gps', 'manual'].includes(p.source), 400, 'INVALID_PHOTO');
    distinct.add(p.sha256);
    const { address } = p;
    require(keys(address, 'CaseHouseNumber,CaseStreetCode,CaseStreetName,CoordinateX,CoordinateY') &&
      plain(address.CaseStreetCode, 10) && /^[0-9]+$/.test(address.CaseStreetCode) &&
      plain(address.CaseStreetName, 100) && plain(address.CaseHouseNumber, 16) &&
      /^[0-9][0-9A-Za-zא-ת /-]{0,15}$/u.test(address.CaseHouseNumber) &&
      Number.isSafeInteger(address.CoordinateX) && Number.isSafeInteger(address.CoordinateY), 400, 'INVALID_ADDRESS');
    size += p.bytes;
    require(size <= MAX_BATCH_BYTES, 413, 'BATCH_TOO_LARGE');
    const orderedAddress = Object.fromEntries(Object.entries(address).sort(([a], [b]) => a < b ? -1 : a === b ? 0 : 1));
    return { address: orderedAddress, bytes: p.bytes, mediaType: p.mediaType, sha256: p.sha256, source: p.source };
  });
  return { photos, size };
}

export async function readBounded(body, max) {
  require(body instanceof ReadableStream, 400, 'BODY_REQUIRED');
  const reader = body.getReader();
  const bytes = new Uint8Array(max);
  let length = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      if (!(value instanceof Uint8Array) || length + value.byteLength > max) {
        await reader.cancel();
        throw new IntakeError(413, 'BODY_TOO_LARGE');
      }
      bytes.set(value, length);
      length += value.byteLength;
    }
  } finally { reader.releaseLock(); }
  return bytes.subarray(0, length);
}

export async function readManifest(request) {
  require((request.headers.get('Content-Type') || '').toLowerCase().split(';')[0].trim() === 'application/json',
    415, 'JSON_REQUIRED');
  const bytes = await readBounded(request.body, 32 * 1024);
  try { return JSON.parse(decoder.decode(bytes)); }
  catch { throw new IntakeError(400, 'INVALID_JSON'); }
}

export class Intake {
  // Private storage methods must make begin, chunk write and completion atomic.
  // Persist only ciphertext, opaque owner/batch keys, digests and state/counts.
  // A secret binding supplies a dedicated AES-GCM key for this store only.
  constructor(store, key) { this.store = store; this.key = key; }
  access(owner, id) {
    require(typeof owner === 'string' && /^[1-9][0-9]{0,22}$/.test(owner), 403, 'ACCESS_DENIED');
    require(typeof id === 'string' && UUID.test(id), 400, 'INVALID_BATCH');
    return `${owner}/${id}`;
  }
  async encrypt(key, field, body) {
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const additionalData = encoder.encode(`parking-intake-v1/${key}/${field}`);
    const ciphertext = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData }, this.key, body));
    const envelope = new Uint8Array(iv.length + ciphertext.length);
    envelope.set(iv); envelope.set(ciphertext, iv.length);
    return envelope;
  }
  async begin(owner, id, input) {
    const batch = this.access(owner, id);
    const { photos, size } = prepareManifest(input);
    const bytes = encoder.encode(JSON.stringify({ schemaVersion: 1, photos }));
    const manifestDigest = await sha(bytes);
    // The private store compares the digest and never overwrites an existing batch.
    const proposal = { manifestDigest, photos, size, photoCount: photos.length, envelope: await this.encrypt(batch, 'manifest', bytes) };
    return this.store.begin(batch, proposal);
  }
  async addOriginal(owner, id, index, request) {
    const batch = this.access(owner, id);
    require(Number.isInteger(index) && index >= 0 && index < MAX_PHOTOS, 400, 'INVALID_ORIGINAL');
    const expected = await this.store.expected(batch, index);
    require(expected, 404, 'ORIGINAL_NOT_FOUND');
    const mediaType = request.headers.get('Content-Type');
    require(mediaType === expected.mediaType || mediaType === 'application/octet-stream', 415, 'ORIGINAL_REQUIRED');
    const bytes = await readBounded(request.body, expected.bytes);
    require(bytes.byteLength === expected.bytes && await sha(bytes) === expected.digest, 409, 'ORIGINAL_MISMATCH');
    const prefix = expected.mediaType === 'image/jpeg' ? [255, 216] : [137, 80, 78, 71, 13, 10, 26, 10];
    require(prefix.every((value, offset) => bytes[offset] === value), 415, 'UNSUPPORTED_ORIGINAL');
    // The client sends a normal file body. Fragment only inside the server for
    // SQLite blob limits. Nothing is stored if the original digest is wrong.
    const envelopes = [];
    for (let offset = 0, part = 0; offset < bytes.byteLength; offset += CHUNK_BYTES, part++) {
      envelopes.push(await this.encrypt(batch, `original/${index}/${part}`, bytes.subarray(offset, offset + CHUNK_BYTES)));
    }
    return this.store.addOriginal(batch, index, expected.digest, envelopes);
  }
  finish(owner, id) { return this.store.finish(this.access(owner, id)); }
  status(owner, id) { return this.store.status(this.access(owner, id)); }
}

// Call only on a verified terminal result from the exact approved writer run.
// Never expose service metadata, internal IDs or contact details to the Shortcut.
export function confirmationLines(verifiedRows, count) {
  require(Number.isInteger(count) && count >= 1 && count <= MAX_PHOTOS && Array.isArray(verifiedRows) &&
    verifiedRows.length === count && verifiedRows.every((entry) => entry && Object.hasOwn(entry, 'caseNumber')),
    409, 'RESULT_NOT_CONFIRMED');
  return verifiedRows.map(({ caseNumber }) => {
    if (caseNumber === null) return 'טרם הוקצה';
    require(typeof caseNumber === 'string' && CASE_NUMBER.test(caseNumber) && caseNumber !== '0000-0000000',
      409, 'RESULT_NOT_CONFIRMED');
    return caseNumber;
  });
}
