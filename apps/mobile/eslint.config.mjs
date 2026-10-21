import baseConfig from '@sl-dlrbvp/config/eslint.base.mjs';

/**
 * Mobile ESLint configuration.
 *
 * Uses the shared workspace base rather than @react-native/eslint-config,
 * which still depends on ESLint 8 (end-of-life). Keeping one ESLint major
 * across the monorepo avoids shipping a deprecated toolchain.
 */
const config = [
  {
    ignores: [
      'node_modules/**',
      'android/**',
      'ios/**',
      'vendor/**',
      'metro.config.js',
      'babel.config.js',
      'jest.config.js',
      'index.js',
    ],
  },
  ...baseConfig,
  {
    files: ['**/*.{ts,tsx}'],
    languageOptions: {
      globals: {
        // React Native runtime globals.
        __DEV__: 'readonly',
        fetch: 'readonly',
        AbortController: 'readonly',
        setTimeout: 'readonly',
        clearTimeout: 'readonly',
        console: 'readonly',
      },
    },
    rules: {
      // ADR-0011 constraint 2: platform branching is for OS concerns only and
      // must never guard a business rule. Reviewers enforce this; the rule
      // below at least makes every occurrence visible in lint output.
      'no-restricted-properties': [
        'warn',
        {
          object: 'Platform',
          property: 'OS',
          message:
            'Platform.OS may only guard OS-level concerns, never business logic (ADR-0011). ' +
            'If this is a business rule, move it into shared code.',
        },
      ],
    },
  },
  {
    files: ['__tests__/**/*.{ts,tsx}'],
    languageOptions: {
      globals: {
        describe: 'readonly',
        it: 'readonly',
        test: 'readonly',
        expect: 'readonly',
        jest: 'readonly',
        beforeEach: 'readonly',
        afterEach: 'readonly',
      },
    },
  },
];

export default config;
