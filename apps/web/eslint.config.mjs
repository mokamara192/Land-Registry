import baseConfig from '@sl-dlrbvp/config/eslint.base.mjs';
import nextCoreWebVitals from 'eslint-config-next/core-web-vitals';
import nextTypeScript from 'eslint-config-next/typescript';

/**
 * eslint-config-next 16 ships flat config directly, so these are spread as-is
 * rather than bridged through FlatCompat (which breaks under ESLint 10).
 */
const config = [
  { ignores: ['.next/**', 'node_modules/**', 'next-env.d.ts'] },
  ...baseConfig,
  ...nextCoreWebVitals,
  ...nextTypeScript,
];

export default config;
