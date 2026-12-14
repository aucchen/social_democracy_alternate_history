#!/usr/bin/env node
/*
 * dendry_win.js - run the project's dendrynexus CLI with Windows path separators normalised.
 *
 * Why: dendrynexus' .dry parser derives the scene id with filename.lastIndexOf('/'), so on native
 * Windows (paths use '\') every file fails with "Cannot extract id or type from filename."
 * This wrapper only normalises the file names handed to the parser; node_modules is not modified.
 * On Linux/macOS/CI it behaves exactly like `npx dendrynexus`.
 *
 * Usage: node tools/i18n/dendry_win.js <dendrynexus args>   e.g.  compile .build_zh -f
 */
'use strict';
const path = require('path');
const Module = require('module');

const lib = path.resolve(__dirname, '..', '..', 'node_modules', 'dendrynexus', 'lib');
const utils = require(path.join(lib, 'cli', 'utils.js'));

const originalFetch = utils.fetchContent;
utils.fetchContent = function (dir, callback) {
  originalFetch(dir, function (err, files) {
    if (err) { return callback(err); }
    files.forEach(function (f) { f.name = f.name.replace(/\\/g, '/'); });
    callback(null, files);
  });
};

process.argv = [process.argv[0], path.join(lib, 'cli', 'main.js')].concat(process.argv.slice(2));
// Load the CLI entry as the main module so its `require.main === module` guard fires.
Module._load(path.join(lib, 'cli', 'main.js'), null, true);
