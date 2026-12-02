// ExpiryLens - Android app
// Copyright (C) 2026 Leproide
// Author: https://github.com/Leproide
// SPDX-License-Identifier: GPL-3.0-or-later
// This program is free software: you can redistribute it and/or modify it under
// the terms of the GNU General Public License as published by the Free Software
// Foundation, either version 3 of the License, or (at your option) any later version.

plugins { id("com.android.application"); id("org.jetbrains.kotlin.android"); id("org.jetbrains.kotlin.plugin.compose") }

// Release signing comes from environment variables (CI secrets or a local
// shell, see RELEASING.md). Without them the release APK is not signed.
val ksPath: String? = System.getenv("EXPIRYLENS_KEYSTORE_PATH")
val ksPassword: String? = System.getenv("EXPIRYLENS_KEYSTORE_PASSWORD")
val ksAlias: String? = System.getenv("EXPIRYLENS_KEY_ALIAS")
val ksKeyPassword: String? = System.getenv("EXPIRYLENS_KEY_PASSWORD")
val hasSigning = listOf(ksPath, ksPassword, ksAlias, ksKeyPassword).all { !it.isNullOrBlank() }

android {
    namespace = "org.expirylens"
    compileSdk = 35
    defaultConfig { applicationId = "org.expirylens"; minSdk = 26; targetSdk = 35; versionCode = 17; versionName = "0.9.2" }
    signingConfigs {
        if (hasSigning) {
            create("release") {
                storeFile = file(ksPath!!)
                storePassword = ksPassword
                keyAlias = ksAlias
                keyPassword = ksKeyPassword
                storeType = "PKCS12"
            }
        }
    }
    buildTypes {
        release { if (hasSigning) signingConfig = signingConfigs.getByName("release") }
    }
    buildFeatures { compose = true }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
}
dependencies {
    implementation(platform("androidx.compose:compose-bom:2024.12.01"))
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.camera:camera-camera2:1.4.1")
    implementation("androidx.camera:camera-lifecycle:1.4.1")
    implementation("androidx.camera:camera-view:1.4.1")
    implementation("androidx.work:work-runtime-ktx:2.10.0")
    implementation("com.google.mlkit:barcode-scanning:17.3.0")
    implementation("com.google.mlkit:text-recognition:16.0.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    testImplementation("junit:junit:4.13.2")
}
