const preset = require('jest-expo/jest-preset');

// @datasoft/shared-api is npm-linked (file:) and ships raw TypeScript, so jest-expo's default
// transformIgnorePatterns (which only whitelists known RN/Expo package names) must also
// whitelist it, or its files are treated as pre-built JS and left untransformed.
const [defaultPattern, ...restPatterns] = preset.transformIgnorePatterns;
const transformIgnorePatterns = [defaultPattern.replace('@expo-google-fonts', '@expo-google-fonts|@datasoft'), ...restPatterns];

// The symlinked shared-api package has no copy of its own (see packages/shared-api/package.json:
// react/@tanstack/react-query are peerDependencies, deliberately not installed there) — force
// every resolution to this project's single copy, or hook/context identity breaks across the
// two module instances (the same problem Vite's resolve.dedupe solves for the bundler).
const moduleNameMapper = {
  ...preset.moduleNameMapper,
  '^react$': require.resolve('react'),
  '^@tanstack/react-query$': require.resolve('@tanstack/react-query'),
};

module.exports = { preset: 'jest-expo', transformIgnorePatterns, moduleNameMapper };
