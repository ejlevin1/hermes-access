import js from "@eslint/js";
import jsxA11y from "eslint-plugin-jsx-a11y";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

// House rules from the hermes-ui-design-system skill: colours, radii, control heights and sizes live in the
// vendored theme (src/hermes/) only; `sx` is for layout.
const themeOnly = [
  {
    selector: "Literal[value=/#[0-9a-fA-F]{3,8}\\b/]",
    message: "No hex colours outside src/hermes/: use theme.palette / theme.hx roles.",
  },
  {
    selector: "TemplateElement[value.raw=/#[0-9a-fA-F]{3,8}\\b/]",
    message: "No hex colours outside src/hermes/: use theme.palette / theme.hx roles.",
  },
  {
    selector: "JSXAttribute[name.name='size']",
    message: "No size= outside src/hermes/: density sizes every control.",
  },
  {
    selector: "Property[key.name='borderRadius'][value.type='Literal'][value.value=/px/]",
    message: "No px radius outside src/hermes/: use borderRadius: 1 (the one theme radius).",
  },
  {
    selector: "Property[key.name=/^(height|minHeight)$/][value.type='Literal'][value.value=/px$/]",
    message: "No px control heights outside src/hermes/: use theme.hx.d metrics.",
  },
];

export default tseslint.config(
  {
    ignores: [
      "dist/",
      "node_modules/",
      "test-results/",
      "playwright-report/",
      "shots/",
      "src/api/generated/",
      "src/hermes/",
    ],
  },
  js.configs.recommended,
  ...tseslint.configs.strict,
  ...tseslint.configs.stylistic,
  {
    files: ["**/*.{ts,tsx}"],
    plugins: { "react-hooks": reactHooks },
    rules: reactHooks.configs.recommended.rules,
  },
  {
    files: ["src/**/*.tsx"],
    ...jsxA11y.flatConfigs.strict,
  },
  {
    files: ["**/*.{js,mjs,ts,tsx}"],
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    rules: {
      "no-restricted-syntax": ["error", ...themeOnly],
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/no-non-null-assertion": "error",
      "@typescript-eslint/consistent-type-imports": "error",
    },
  },
);
