import { IntakeError } from './intake.mjs';

const UPLOAD_HOURS = 24;
const MAX_ACTIVE_BYTES = 64 * 1024 * 1024;
const MAX_ACTIVE_BATCHES = 8;
const cutOff = now => now - UPLOAD_HOURS * 3600_000;
const reject = (status, code) => { throw new IntakeError(status, code); };

// Adapter for SQLite-backed Cloudflare Durable Object Storage. Bind this only
// inside the DO, not to a caller-controlled database or namespace. Scope each
// object to one authenticated enrolled owner. No SQL values are interpolated.
export class SQLiteCandidateStore {
  constructor(storage, owner, clock = Date.now) {
    if (typeof owner !== 'string' || !/^[1-9][0-9]{0,22}$/.test(owner)) reject(403, 'ACCESS_DENIED');
    this.owner = owner;
    this.storage = storage;
    this.sql = storage.sql;
    this.clock = clock;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS batches (
      id TEXT PRIMARY KEY, digest TEXT NOT NULL, envelope BLOB NOT NULL,
      bytes INTEGER NOT NULL, photos INTEGER NOT NULL, created_at INTEGER NOT NULL,
      state TEXT NOT NULL CHECK(state IN ('uploading','queued'))
    )`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS originals (
      batch TEXT NOT NULL REFERENCES batches(id), idx INTEGER NOT NULL,
      digest TEXT NOT NULL, bytes INTEGER NOT NULL, mediaType TEXT NOT NULL,
      present INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(batch, idx)
    )`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS encrypted_parts (
      batch TEXT NOT NULL, idx INTEGER NOT NULL, part INTEGER NOT NULL, envelope BLOB NOT NULL,
      PRIMARY KEY(batch, idx, part), FOREIGN KEY(batch, idx) REFERENCES originals(batch, idx)
    )`);
  }
  first(query, ...params) { return [...this.sql.exec(query, ...params)][0]; }
  row(id) {
    if (!id.startsWith(`${this.owner}/`)) reject(404, 'BATCH_NOT_FOUND');
    return this.first('SELECT id,digest,photos,state,created_at FROM batches WHERE id = ?', id);
  }
  info(row) { return { status: row.state, reportCount: row.photos }; }
  begin(id, record) {
    return this.storage.transactionSync(() => {
      const existing = this.row(id);
      const now = this.clock();
      if (existing) {
        if (existing.digest !== record.manifestDigest) reject(409, 'BATCH_CONFLICT');
        if (existing.state === 'uploading' && existing.created_at < cutOff(now)) reject(410, 'UPLOAD_EXPIRED');
        return this.info(existing);
      }
      // Do not silently delete an expired identity and permit replay. Retention,
      // tombstones and operator cleanup are separate, never touching queued work.
      const quota = this.first('SELECT COUNT(*) AS count, COALESCE(SUM(bytes),0) AS bytes FROM batches');
      if (quota.count >= MAX_ACTIVE_BATCHES || quota.bytes + record.size > MAX_ACTIVE_BYTES) {
        reject(429, 'QUEUE_FULL');
      }
      this.sql.exec('INSERT INTO batches VALUES (?, ?, ?, ?, ?, ?, ?)', id, record.manifestDigest,
        record.envelope, record.size, record.photoCount, now, 'uploading');
      for (const [idx, photo] of record.photos.entries()) {
        this.sql.exec('INSERT INTO originals (batch,idx,digest,bytes,mediaType) VALUES (?,?,?,?,?)',
          id, idx, photo.sha256, photo.bytes, photo.mediaType);
      }
      return this.info(this.row(id));
    });
  }
  expected(id, index) {
    const row = this.row(id);
    if (row?.state === 'uploading' && row.created_at < cutOff(this.clock())) reject(410, 'UPLOAD_EXPIRED');
    return this.first('SELECT digest,bytes,mediaType FROM originals WHERE batch=? AND idx=?', id, index);
  }
  addOriginal(id, index, digest, envelopes) {
    return this.storage.transactionSync(() => {
      const row = this.row(id);
      const part = this.first('SELECT digest,present FROM originals WHERE batch=? AND idx=?', id, index);
      if (!row || !part) reject(404, 'ORIGINAL_NOT_FOUND');
      if (part.digest !== digest) reject(409, 'ORIGINAL_MISMATCH');
      if (part.present) return { status: row.state, acceptedOriginal: index };
      if (row.state !== 'uploading') reject(409, 'UPLOAD_CLOSED');
      if (row.created_at < cutOff(this.clock())) reject(410, 'UPLOAD_EXPIRED');
      for (const [part, envelope] of envelopes.entries()) {
        this.sql.exec('INSERT INTO encrypted_parts VALUES (?,?,?,?)', id, index, part, envelope);
      }
      this.sql.exec('UPDATE originals SET present=1 WHERE batch=? AND idx=? AND present=0', id, index);
      return { status: 'uploading', acceptedOriginal: index };
    });
  }
  finish(id) {
    return this.storage.transactionSync(() => {
      const row = this.row(id);
      if (!row) reject(404, 'BATCH_NOT_FOUND');
      if (row.state === 'queued') return this.info(row);
      if (row.created_at < cutOff(this.clock())) reject(410, 'UPLOAD_EXPIRED');
      if (this.first('SELECT 1 AS pending FROM originals WHERE batch=? AND present=0 LIMIT 1', id)) {
        reject(409, 'ORIGINALS_MISSING');
      }
      this.sql.exec('UPDATE batches SET state=? WHERE id=? AND state=?', 'queued', id, 'uploading');
      return this.info(this.row(id));
    });
  }
  status(id) {
    const row = this.row(id);
    if (!row) reject(404, 'BATCH_NOT_FOUND');
    if (row.state === 'uploading' && row.created_at < cutOff(this.clock())) reject(410, 'UPLOAD_EXPIRED');
    return this.info(row);
  }
}
