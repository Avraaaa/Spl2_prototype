const { getDefaultConfig } = require('expo/metro-config');
const path = require('node:path');

const projectRoot = __dirname;
const monorepoRoot = path.resolve(projectRoot, '../..');

const config = getDefaultConfig(projectRoot);

// @datasoft/shared-api is npm-linked (file:) from packages/shared-api, outside this
// project's own directory, so Metro needs to watch it and resolve its symlink for changes
// to be picked up and for the package to be found at all.
config.watchFolders = [monorepoRoot];
config.resolver.unstable_enableSymlinks = true;
config.resolver.nodeModulesPaths = [
  path.resolve(projectRoot, 'node_modules'),
  path.resolve(monorepoRoot, 'packages/shared-api/node_modules'),
];

module.exports = config;
