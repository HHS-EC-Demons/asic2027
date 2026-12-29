#!/bin/sh
# gets chromium for our page tests, and libraries only where a computer lacks one
set -e
npm install --no-save --no-package-lock --silent "playwright@$PLAYWRIGHT"
npx playwright install chromium > /dev/null
node -e 'import("playwright").then((p) => p.chromium.launch()).then((b) => b.close())' 2> /dev/null || npx playwright install-deps chromium > /dev/null
