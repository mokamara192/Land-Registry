module.exports = {
  presets: ['module:@react-native/babel-preset'],
  plugins: [
    // Zod v4 (used by @sl-dlrbvp/validation) ships `export * as ns from '...'`.
    // React Native's Babel preset does not transform that form, so Metro fails
    // to bundle the shared validation package without this plugin.
    '@babel/plugin-transform-export-namespace-from',
  ],
};
