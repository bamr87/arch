import { defineConfig, globalIgnores } from 'eslint/config';
import tseslint from 'typescript-eslint';
import reactHooks from 'eslint-plugin-react-hooks';

export default defineConfig([
  globalIgnores(['dist', 'node_modules', 'src/lib/api.gen.ts']),
  {
    files: ['src/**/*.{ts,tsx}', 'e2e/**/*.ts'],
    extends: [tseslint.configs.recommended],
  },
  { files: ['src/**/*.{ts,tsx}'], extends: [reactHooks.configs.flat.recommended] },
  {
    // The server decides what a view shows, and React Flow needs its own copy to drag. An effect
    // carries each new answer into that copy.
    files: ['src/studio/Canvas.tsx'],
    rules: { 'react-hooks/set-state-in-effect': 'off' },
  },
]);
