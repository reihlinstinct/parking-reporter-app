pluginManagement {
    repositories {
        // KSP's marker and implementation are published on Maven Central.
        // Keep this group off Google and the Plugin Portal redirect path.
        // A Google Cloud Storage-hosted mirror of Central goes first: CI runners
        // hit Central 429 rate limits. It is not an official Google or Maven
        // Central service and has no stated support guarantee. The version is
        // pinned in build.gradle.kts, but this root Android build has no
        // dependency-verification metadata, so the mirror's bytes are unchecked.
        exclusiveContent {
            forRepositories(
                maven { name = "GoogleMavenCentralMirror"; url = uri("https://maven-central.storage-download.googleapis.com/maven2") },
                mavenCentral(),
                maven { name = "KspCentralAlternate"; url = uri("https://repo1.maven.org/maven2") }
            )
            filter { includeGroup("com.google.devtools.ksp") }
        }
        google()
        // Google-hosted Central mirror first: shields plugin resolution
        // (e.g. the Kotlin plugin marker) from Central runner rate limits.
        maven { name = "GoogleMavenCentralMirror"; url = uri("https://maven-central.storage-download.googleapis.com/maven2") }
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        exclusiveContent {
            forRepositories(
                maven { name = "GoogleMavenCentralMirror"; url = uri("https://maven-central.storage-download.googleapis.com/maven2") },
                mavenCentral(),
                maven { name = "KspCentralAlternate"; url = uri("https://repo1.maven.org/maven2") }
            )
            filter { includeGroup("com.google.devtools.ksp") }
        }
        google()
        // Same Google-hosted Central mirror first: shields ordinary dependency
        // resolution from Maven Central runner rate limits.
        maven { name = "GoogleMavenCentralMirror"; url = uri("https://maven-central.storage-download.googleapis.com/maven2") }
        mavenCentral()
        // Off-Central groups probe Central after a mirror miss and can die on a
        // 429 there; exclusive routing keeps them on Jitpack only.
        exclusiveContent {
            forRepositories(
                maven { url = uri("https://jitpack.io") }
            )
            filter { includeGroup("cz.adaptech.tesseract4android") }
        }
    }
}
rootProject.name = "ParkingReporter"
include(":app")
