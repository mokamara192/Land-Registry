import js from '@eslint/js';
import tseslint from 'typescript-eslint';

/**
 * Shared flat ESLint configuration for SL-DLRBVP TypeScript workspaces.
 *
 * Project-specific configs should spread this and then add their framework
 * plugin (e.g. eslint-config-next for the web app).
 */
export default tseslint.config(
  {
    ignores: ['**/dist/**', '**/build/**', '**/.next/**', '**/coverage/**', '**/node_modules/**'],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    rules: {
      // Unused variables are an error, but an explicit _ prefix opts out.
      '@typescript-eslint/no-unused-vars': [
        'error',
        { argsIgnorePattern: '^_', varsIgnorePattern: '^_' },
      ],
      // The prototype must not ship silent type escapes.
      '@typescript-eslint/no-explicit-any': 'error',
      // Business logic must not be hidden behind console output.
      'no-console': ['warn', { allow: ['warn', 'error'] }],
      eqeqeq: ['error', 'always'],
      'prefer-const': 'error',
      'no-var': 'error',
    },
  },
);
