const { withProjectBuildGradle } = require('expo/config-plugins');

/**
 * Scopes JitPack exclusiveContent strictly to `com.github.Dimezis` (so Maven Central packages
 * under `com.github.bumptech.glide` and `com.github.penfeizhou.*` continue resolving from
 * Maven Central), and places Google's official GCS Maven Central mirror ahead of
 * `repo.maven.apache.org` in both `buildscript` and `allprojects`.
 */
module.exports = function withMavenMirrorFix(config) {
  return withProjectBuildGradle(config, (cfg) => {
    if (cfg.modResults.language === 'groovy' && typeof cfg.modResults.contents === 'string') {
      const gcsLine = "maven { url 'https://maven-central.storage-download.googleapis.com/maven2/' }";
      const allProjectsSnippet = `
    repositories {
      exclusiveContent {
        forRepository {
          maven { url 'https://www.jitpack.io' }
        }
        filter {
          includeGroup "com.github.Dimezis"
        }
      }
      ${gcsLine}
`;
      if (!cfg.modResults.contents.includes('maven-central.storage-download.googleapis.com')) {
        cfg.modResults.contents = cfg.modResults.contents
          .replace(
            /buildscript\s*\{\s*repositories\s*\{/,
            `buildscript {\n  repositories {\n    ${gcsLine}`
          )
          .replace(
            /allprojects\s*\{\s*repositories\s*\{/,
            `allprojects {\n${allProjectsSnippet}`
          );
      }
    }
    return cfg;
  });
};
