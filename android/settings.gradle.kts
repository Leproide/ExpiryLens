// ExpiryLens - Author: https://github.com/Leproide - SPDX-License-Identifier: GPL-3.0-or-later
pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS); repositories { google(); mavenCentral() } }
rootProject.name = "ExpiryLens"
include(":app")
