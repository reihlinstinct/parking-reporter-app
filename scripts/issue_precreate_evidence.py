"""Authenticated closed-profile historical pre-create proof verifier.

No municipal effects. The caller supplies fresh fixed-repository GitHub reads,
actual completed job log bytes and digest-verified artifact bytes. Package data
cannot declare itself verified.
"""
import hashlib
import io
import json
import tarfile
import zipfile

from approved_batch_history import decrypt_claim
from approved_report import canonical
from issue_precreate_continuation import validate
from live_batch_input import need

# Public source fingerprints of the reviewed single-case boundary. Not case IDs.
SOURCE_FILES = {
    '.github/workflows/approved-case-batch.yml': '8476ef868888abf595d5b445a45cedd94f719cae26f93efdb2a3e42f96d84938',
    'api-bridge/build.gradle.kts': '1b6e55eb7e2212ab5a4b4ae00cdd7b96b3f1e4f89e815bbade93ed8b9e2b99a2',
    'scripts/verify_bridge_wrapper.sh': '7984a488ef09e31ce4a7a8ed8e4b25a36f5561504bcc7ab25e73a439a6ec0664',
    'app/src/test/java/io/github/reihlinstinct/reporter/municipal/ApprovedReportBatchBridge.kt': '98665fa0fc0b3e2f1adf0ba383a3f3f8147601d4bccb955a8b7fade91b1310a5',
    'app/src/test/java/io/github/reihlinstinct/reporter/municipal/ApprovedReportCiBridge.kt': '8b1f81f30f92c289ebe8b578c61e470511023fad7909245d17068bea95eabc7f',
    'app/src/main/java/io/github/reihlinstinct/reporter/municipal/MunicipalClient.kt': '7b0761e742c2e28cb646cff6adabdd8e0f7827d5c0de70a3719d7df5c54c7099',
    'scripts/approved_report.py': '6b490523a632abe2397ec2bbac700ed4245fb97de8d92998e6fddc99df7fad95',
    'scripts/ci_issue_batch.py': '411847a51514eb5d8d483860fe7aa1bff8d47c4818e75a8f9f28f6f9a90263a9',
    'scripts/approved_batch_worker.py': 'b41f35b020fc6af6700f2e61faad93b32b341606ab1638c4128b21c5558b65c8',
    'scripts/issue_claim_store.py': 'd675ec1a3f3560a5d2dc5b075df912042b7510df903a9d3f05adb53d957fde1c',
    'scripts/supervised_api_trial.py': ('8a04cb63b7df7fc89e4b4f6a14a96d935f'
                                        '8184c421afe2456969efaee4babf90'),
    'scripts/live_batch_hybrid.py': 'b9363fdd2436478112b25fcab1055091fa31f486fef028bd2ebace953e51cdfa',
}


def verify(proof, *, run, jobs, artifact_metadata, artifact_zip, job_log,
           source_bytes,
           claim_cipher, claim_blob, password):
    need(proof['priorSource']=='77a0a41a2b3dee666854d0e1722de5cc4fdbf900',
         'unreviewed historical commit refused')
    need(run.get('id') == int(proof['priorRunId']) and run.get('run_attempt') == 1 and
         run.get('status') == 'completed' and run.get('conclusion') == 'failure' and
         run.get('head_sha') == proof['priorSource'] and run.get('head_branch') == 'main' and
         run.get('event') == 'workflow_dispatch' and
         run.get('path') == '.github/workflows/approved-case-batch.yml' and
         run.get('actor', {}).get('id') == 337939899 and
         run.get('repository', {}).get('id') == 1411863751, 'historical run refused')
    need(len(jobs) == 2 and {j.get('name') for j in jobs} == {'batch-source', 'submit-batch'},
         'single source/execution job inventory required')
    source = next(j for j in jobs if j['name'] == 'batch-source')
    execution = next(j for j in jobs if j['name'] == 'submit-batch')
    need(source.get('conclusion') == 'success' and execution.get('conclusion') == 'failure' and
         all(j.get('status') == 'completed' for j in jobs), 'historical jobs incomplete')
    need(set(source_bytes) == set(SOURCE_FILES) and
         all(hashlib.sha256(source_bytes[p]).hexdigest() == h for p, h in SOURCE_FILES.items()),
         'historical source profile refused')
    need(artifact_metadata.get('workflow_run', {}).get('id') == int(proof['priorRunId']) and
         artifact_metadata.get('name') == 'approved-batch-encrypted' and
         artifact_metadata.get('expired') is False and
         artifact_metadata.get('digest') == 'sha256:' + proof['priorArtifactSHA256'] and
         hashlib.sha256(artifact_zip).hexdigest() == proof['priorArtifactSHA256'],
         'historical artifact integrity refused')
    need(len(artifact_zip) <= 64*1024*1024 and len(job_log) <= 16*1024*1024 and
         hashlib.sha256(job_log).hexdigest() == proof['priorLogSHA256'], 'historical log refused')
    # Input is the complete execution-job log downloaded by its fresh job ID.
    lines = job_log.decode('utf-8', errors='strict').splitlines()
    fatal = [i for i, line in enumerate(lines) if
             'APPROVED_BATCH_HISTORY_REFUSED reason=INVALID_JSON' in line]
    stop = [i for i, line in enumerate(lines) if 'APPROVED_BATCH_STOPPED_RECONCILE_NO_REPLAY' in line]
    need(len(fatal) == 1 and len(stop) == 1 and stop[0] == fatal[0]+1 and
         any('Process completed with exit code 1' in x for x in lines[stop[0]+1:stop[0]+4]) and
         not any('APPROVED_BATCH_COMPLETE_ENCRYPTED_RECEIPTS_NO_REPLAY' in x for x in lines),
         'historical fatal ordering refused')
    evidence_result, evidence_history, response_trace = decode_artifact(artifact_zip, password)
    need(evidence_result == {'reports': []} and isinstance(evidence_history, dict) and
         evidence_history.get('issueMode') is True and
         len(response_trace) == 1 and response_trace[0].get('endpoint') == 'Login' and
         response_trace[0].get('status') == 200, 'historical evidence shape refused')
    need(hashlib.sha256(claim_cipher).hexdigest() == proof['priorClaimSHA256'] and
         hashlib.sha1(b'blob '+str(len(claim_cipher)).encode()+b'\0'+claim_cipher).hexdigest() == claim_blob,
         'live held ciphertext refused')
    claim = json.loads(decrypt_claim(claim_cipher, password))
    validate(claim, proof, current_blob=claim_blob,
             current_cipher_sha=hashlib.sha256(claim_cipher).hexdigest(), verified_proof=proof)
    return claim, dict(proof)


def decode_artifact(artifact_zip, password):
    """Bind decoded diagnostics to the exact digest-verified outer ZIP bytes."""
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes, padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    with zipfile.ZipFile(io.BytesIO(artifact_zip)) as z:
        need(z.namelist() == ['approved-case-batch-evidence.tgz.enc'] and
             z.infolist()[0].file_size <= 64*1024*1024, 'artifact ZIP refused')
        encrypted = z.read(z.namelist()[0])
    need(encrypted.startswith(b'Salted__') and len(encrypted) > 32, 'artifact envelope refused')
    material = PBKDF2HMAC(algorithm=hashes.SHA256(), length=48,
                         salt=encrypted[8:16], iterations=200000).derive(password)
    decoder = Cipher(algorithms.AES(material[:32]), modes.CBC(material[32:])).decryptor()
    padded = decoder.update(encrypted[16:]) + decoder.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    archive = unpadder.update(padded) + unpadder.finalize()
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:gz') as t:
        members = t.getmembers()
        need(sum(m.size for m in members) <= 64*1024*1024 and
             all(not m.name.startswith('/') and '..' not in m.name.split('/') and
                 (m.isfile() or m.isdir()) for m in members), 'artifact TAR refused')
        by_name = {m.name.removeprefix('./'): m for m in members if m.isfile()}
        need(len(by_name) == sum(m.isfile() for m in members), 'duplicate artifact entry')
        def get(name):
            need(name in by_name and by_name[name].size <= 1024*1024, 'artifact evidence missing')
            return t.extractfile(by_name[name]).read()
        result = json.loads(decrypt_claim(get('result.json.enc'), password))
        history = json.loads(decrypt_claim(get('history-check.json.enc'), password))
        responses = [json.loads(x) for x in get('response-private.jsonl').splitlines()]
        return result, history, responses
