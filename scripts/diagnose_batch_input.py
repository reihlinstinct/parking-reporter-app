"""Exact encrypted input read/decrypt/schema probe. No filing, claims or history writes."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from approved_batch_worker import source_guard
from fetch_live_batch import stage, NoRedirect
from issue_batch_package import validate


def diagnose(env, *, source=source_guard, fetch=stage, decrypt=subprocess.run, reader=validate,
             root_parent=None, opener=None):
    phase='SOURCE';root=None
    try:
        # Reuse all main/owner/expiry/pin/green-source checks. No submission follows.
        source(env)
        phase='STAGING'
        root=Path(tempfile.mkdtemp(prefix='batch-input-check-',dir=root_parent))
        os.chmod(root,0o700)
        class ReadOnly:
            def open(self, request, timeout):
                try:
                    return (opener or urllib.request.build_opener(NoRedirect())).open(request,timeout=timeout)
                except urllib.error.HTTPError as error:
                    print('BATCH_INPUT_HTTP status='+str(error.code if error.code in {401,403,404,429,500,502,503,504} else 0))
                    raise
                except TimeoutError:
                    print('BATCH_INPUT_TRANSPORT reason=TIMEOUT');raise
                except BaseException:
                    print('BATCH_INPUT_TRANSPORT reason=UNAVAILABLE');raise
        fetch(root/'input.zip.enc',env=env,opener=ReadOnly(),encrypted_only=True)
        print('BATCH_INPUT_PHASE FETCH_OK')
        phase='DECRYPT'
        decrypt(['openssl','enc','-d','-aes-256-cbc','-pbkdf2','-md','sha256','-iter','200000',
                 '-in',str(root/'input.zip.enc'),'-out',str(root/'input.zip'),'-pass','env:TRIAL_DATA_KEY'],
                env={k:env[k] for k in ('PATH','TRIAL_DATA_KEY') if k in env},check=True,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
        print('BATCH_INPUT_PHASE DECRYPT_OK')
        phase='VALIDATE'
        reader(root/'input.zip')
        print('BATCH_INPUT_PHASE VALIDATE_OK')
        return 0
    except BaseException:
        print('BATCH_INPUT_REFUSED phase='+phase)
        return 1
    finally:
        if root is not None:shutil.rmtree(root)


def main():
    return diagnose(dict(os.environ))

if __name__=='__main__':raise SystemExit(main())
