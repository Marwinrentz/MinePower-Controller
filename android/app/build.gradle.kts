import java.util.Properties

plugins { id("com.android.application") }

// Signierung: Zugangsdaten liegen außerhalb des Repos. Der Pfad kommt aus der
// Umgebungsvariable MINEPOWER_KEYSTORE_PROPERTIES (storeFile, storePassword,
// keyAlias, keyPassword). Fehlt sie, entsteht eine unsignierte Release-APK.
val signing = System.getenv("MINEPOWER_KEYSTORE_PROPERTIES")?.let { path ->
    Properties().apply { file(path).inputStream().use { load(it) } }
}

android {
    namespace = "de.minepower.app"
    compileSdk = 36

    defaultConfig {
        applicationId = "de.minepower.app"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "1.0.0"
    }
    signingConfigs {
        if (signing != null) create("release") {
            storeFile = file(signing.getProperty("storeFile"))
            storePassword = signing.getProperty("storePassword")
            keyAlias = signing.getProperty("keyAlias")
            keyPassword = signing.getProperty("keyPassword")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
            signingConfig = signingConfigs.findByName("release")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    androidResources { localeFilters += listOf("de", "en") }
    lint { abortOnError = true }
    testOptions { unitTests.isIncludeAndroidResources = true }
}

dependencies {
    implementation("androidx.activity:activity:1.12.4")
    implementation("androidx.core:core:1.17.0")
    implementation("androidx.webkit:webkit:1.14.0")
    testImplementation("junit:junit:4.13.2")
    testImplementation("androidx.test:core:1.7.0")
    testImplementation("org.robolectric:robolectric:4.16")
    testImplementation("org.json:json:20250517")
}
