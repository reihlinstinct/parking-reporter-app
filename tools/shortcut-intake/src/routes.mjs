import { IntakeError, readManifest } from './intake.mjs';

const UUID_PATH = /^\/v1\/batches\/([a-f0-9-]{36})(?:\/(originals\/([0-9]{1,2})|complete))?$/;
const SUCCESS_JSON = { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store',
  'X-Content-Type-Options': 'nosniff' };
const reply = (status, body) => new Response(JSON.stringify(body), { status, headers: SUCCESS_JSON });

// Keep the host's auth/session broker and DO bindings separate. By default
// every request is denied. A broker must verify an expiring, audience-bound
// session and current producer enrollment, not accept owner IDs from clients.
export function producerRoutes({ sessionFor = async () => null, intakeFor } = {}) {
  return async function handle(request) {
    try {
      const url = new URL(request.url);
      const parts = UUID_PATH.exec(url.pathname);
      if (url.search || !parts) return reply(404, { error: 'NOT_FOUND' });
      const [, id, action, original] = parts;
      const isStatus = request.method === 'GET' && !action;
      const isBegin = request.method === 'PUT' && !action;
      const isOriginal = request.method === 'PUT' && original !== undefined;
      const isComplete = request.method === 'POST' && action === 'complete';
      if (!(isStatus || isBegin || isOriginal || isComplete)) return reply(405, { error: 'METHOD_NOT_ALLOWED' });
      const session = await sessionFor(request);
      if (!session || typeof session.owner !== 'string' || !/^[1-9][0-9]{0,22}$/.test(session.owner) ||
          !Array.isArray(session.scopes) || !session.scopes.includes(isStatus ? 'own-batch-status' : 'enqueue')) {
        return reply(403, { error: 'ACCESS_DENIED' });
      }
      const intake = await intakeFor(session.owner);
      let result;
      if (isStatus) result = await intake.status(session.owner, id);
      if (isBegin) result = await intake.begin(session.owner, id, await readManifest(request));
      if (isOriginal) result = await intake.addOriginal(session.owner, id, Number(original), request);
      if (isComplete) {
        if (request.body !== null) return reply(400, { error: 'EMPTY_BODY_REQUIRED' });
        result = await intake.finish(session.owner, id);
      }
      // This slice only exposes candidate upload/queue states: no allocated
      // numbers, internal report IDs, dispatch or claims. Add terminal receipt
      // response only when the separately reviewed operator adapter is ready.
      const output = { batchId: id, status: result.status };
      if (isOriginal) output.acceptedOriginal = result.acceptedOriginal;
      else output.reportCount = result.reportCount;
      return reply(result.status === 'queued' ? 202 : 200, output);
    } catch (err) {
      if (err instanceof IntakeError) return reply(err.status, { error: err.message });
      return reply(503, { error: 'INTAKE_UNAVAILABLE' });
    }
  };
}
