#!/usr/bin/env python3
"""Compile only the inactive contract and its JUnit tests, no Android/Gradle/network.
Requires JAVA_HOME=JDK17+, and Maven/Gradle artifacts in --cache (Gradle files-2.1
layout). Use --java and --cache to choose installations; no machine-specific paths.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument('--cache', type=Path, default=Path.home()/'.gradle/caches/modules-2/files-2.1')
    p.add_argument('--java', default=str(Path(os.environ['JAVA_HOME'])/'bin/java') if os.environ.get('JAVA_HOME') else shutil.which('java'))
    a = p.parse_args()
    artifacts = [('org.jetbrains.kotlin', 'kotlin-compiler-embeddable', '2.4.21'),
                 ('org.jetbrains.kotlin', 'kotlin-stdlib', '2.4.21'),
                 ('org.jetbrains.kotlin', 'kotlin-script-runtime', '2.4.21'),
                 ('org.jetbrains.kotlin', 'kotlin-reflect', '1.6.10'),
                 ('org.jetbrains.kotlinx', 'kotlinx-coroutines-core-jvm', '1.8.0'),
                 ('org.jetbrains', 'annotations', '13.0'), ('junit', 'junit', '4.13.2'),
                 ('org.hamcrest', 'hamcrest-core', '1.3'), ('org.json','json','20260814'), ('com.squareup.okhttp3','okhttp-jvm','5.5.1'), ('com.squareup.okio','okio-jvm','3.18.1')]
    jars = []
    for group, artifact, version in artifacts:
        found = list((a.cache/group/artifact/version).glob(f'*/{artifact}-{version}.jar'))
        if len(found) != 1:
            p.error(f'Need exactly one cached {group}:{artifact}:{version}, found {len(found)}. Resolve through your normal approved Maven/Gradle setup first.')
        jars.append(str(found[0]))
    cp = os.pathsep.join(jars)
    sources = [a.root/'app/src'/kind/'java/io/github/reihlinstinct/reporter/municipal'/name for kind, name in
               [('main', 'NativeWireIntentSession.kt'), ('test', 'NativeWireIntentSessionTest.kt'), ('main', 'EncryptedNativeIntentJournal.kt'), ('test', 'EncryptedNativeIntentJournalTest.kt'), ('main','FencedNativeJournalStore.kt'), ('test','FencedNativeJournalStoreTest.kt'), ('main','NativeWireBinding.kt'), ('test','ReviewedPayloadBindingRegressionTest.kt'), ('test','NativeDurableWireBindingTest.kt'), ('main','MunicipalClient.kt'), ('main','PythonJson.kt'), ('main','ResponseDiagnostics.kt'), ('main','MunicipalErrors.kt')]]
    sources += [a.root/'app/src/main/java/io/github/reihlinstinct/reporter/core'/name for name in ['MunicipalSubjects.kt','CityTopicCache.kt']]
    with tempfile.TemporaryDirectory(prefix='native-intent-tests-') as out:
        subprocess.run([a.java, '-cp', cp, 'org.jetbrains.kotlin.cli.jvm.K2JVMCompiler',
                        '-no-stdlib', '-no-reflect', '-classpath', cp, '-jvm-target', '17',
                        '-d', out, *map(str, sources)], check=True)
        subprocess.run([a.java, '-cp', out+os.pathsep+cp, 'org.junit.runner.JUnitCore',
                        'io.github.reihlinstinct.reporter.municipal.NativeWireIntentSessionTest',
                        'io.github.reihlinstinct.reporter.municipal.EncryptedNativeIntentJournalTest', 'io.github.reihlinstinct.reporter.municipal.FencedNativeJournalStoreTest', 'io.github.reihlinstinct.reporter.municipal.ReviewedPayloadBindingRegressionTest', 'io.github.reihlinstinct.reporter.municipal.NativeDurableWireBindingTest'], check=True)


if __name__ == "__main__":
    main()
