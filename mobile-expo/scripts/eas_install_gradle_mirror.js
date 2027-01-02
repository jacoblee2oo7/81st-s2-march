#!/usr/bin/env node
/**
 * EAS Build hook: installs a global Gradle init script (~/.gradle/init.d/maven-mirror.gradle)
 * on EAS Cloud runners so EVERY Gradle repository container (root, subprojects, buildscript,
 * pluginManagement, and includeBuild composite builds like expo-gradle-plugin & react-native-gradle-plugin)
 * rewrites repo.maven.apache.org / repo1.maven.org to Google's GCS Maven Central mirror.
 * Prevents HTTP 429 Too Many Requests from Maven Central on shared cloud builder IPs.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

if (!process.env.EAS_BUILD) {
  process.exit(0);
}

const INIT_SCRIPT = `// Auto-installed on EAS Cloud runner to avoid Maven Central 429 rate limits
def GCS_MIRROR = java.net.URI.create('https://maven-central.storage-download.googleapis.com/maven2/')

def patchRepos = { repos ->
  if (repos == null) return
  repos.all { repo ->
    if (repo instanceof org.gradle.api.artifacts.repositories.MavenArtifactRepository) {
      def u = repo.url?.toString() ?: ''
      if (u.contains('repo.maven.apache.org/maven2') || u.contains('repo1.maven.org/maven2')) {
        repo.setUrl(GCS_MIRROR)
      }
    }
  }
}

gradle.beforeSettings { settings ->
  try { patchRepos(settings.buildscript.repositories) } catch (Throwable ignored) {}
  try { patchRepos(settings.pluginManagement.repositories) } catch (Throwable ignored) {}
}

gradle.settingsEvaluated { settings ->
  try { patchRepos(settings.pluginManagement.repositories) } catch (Throwable ignored) {}
  try { patchRepos(settings.dependencyResolutionManagement.repositories) } catch (Throwable ignored) {}
}

gradle.allprojects { project ->
  patchRepos(project.buildscript.repositories)
  patchRepos(project.repositories)
}
`;

const targets = new Set([
  path.join(os.homedir(), '.gradle', 'init.d'),
]);
if (process.env.GRADLE_USER_HOME) {
  targets.add(path.join(process.env.GRADLE_USER_HOME, 'init.d'));
}

for (const dir of targets) {
  fs.mkdirSync(dir, { recursive: true });
  const file = path.join(dir, 'maven-mirror.gradle');
  fs.writeFileSync(file, INIT_SCRIPT, 'utf8');
  console.log(`[eas_install_gradle_mirror] Installed GCS Maven Central mirror -> ${file}`);
}
