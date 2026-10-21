const path = require('node:path');

const { getDefaultConfig, mergeConfig } = require('@react-native/metro-config');

/**
 * Metro configuration for the SL-DLRBVP monorepo.
 *
 * Metro does not follow symlinks or look outside the project root by default,
 * so a workspace app must be told where the shared packages and the hoisted
 * node_modules live. Without this, importing @sl-dlrbvp/shared-types fails at
 * bundle time.
 *
 * @type {import('@react-native/metro-config').MetroConfig}
 */
const projectRoot = __dirname;
const workspaceRoot = path.resolve(projectRoot, '../..');

const config = {
  // Watch the whole workspace so edits to packages/* trigger a rebuild.
  watchFolders: [workspaceRoot],
  resolver: {
    // Resolve from the app first, then the hoisted workspace root.
    nodeModulesPaths: [
      path.resolve(projectRoot, 'node_modules'),
      path.resolve(workspaceRoot, 'node_modules'),
    ],
    // Shared packages ship TypeScript source, which Metro compiles via Babel.
    sourceExts: ['ts', 'tsx', 'js', 'jsx', 'json', 'cjs', 'mjs'],
  },
};

module.exports = mergeConfig(getDefaultConfig(projectRoot), config);
