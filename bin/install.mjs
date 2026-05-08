#!/usr/bin/env node
/**
 * skill-orchestrator installer
 * Copies SKILL.md and orchestrator modules to IDE-specific directories
 * following the FSD3 pattern.
 *
 * Usage:
 *   npx -p git+https://your-repo/skill-orchestrator.git skill-orchestrator
 */

import fs from "fs";
import path from "path";
import os from "os";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const HOME = os.homedir();

// IDE-specific skill directories
const INSTALL_TARGETS = [
  { name: "Hermes", dir: path.join(HOME, ".hermes", "skills", "skill-orchestrator") },
  { name: "Cursor", dir: path.join(HOME, ".cursor", "skills", "skill-orchestrator") },
  { name: "Generic", dir: path.join(HOME, ".agents", "skills", "skill-orchestrator") },
];

// Files to copy
const FILES_TO_COPY = [
  "SKILL.md",
  "orchestrator",
  "schemas",
  "templates",
];

function copyRecursive(src, dest) {
  if (!fs.existsSync(src)) return;
  const stat = fs.statSync(src);
  if (stat.isDirectory()) {
    fs.mkdirSync(dest, { recursive: true });
    for (const file of fs.readdirSync(src)) {
      copyRecursive(path.join(src, file), path.join(dest, file));
    }
  } else {
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.copyFileSync(src, dest);
  }
}

function install() {
  console.log("\n skill-orchestrator installer\n");

  for (const target of INSTALL_TARGETS) {
    const exists = fs.existsSync(path.dirname(target.dir));
    if (!exists) {
      console.log(`  Skipping ${target.name} (directory not found: ${path.dirname(target.dir)})`);
      continue;
    }

    console.log(`  Installing to ${target.name}: ${target.dir}`);
    fs.mkdirSync(target.dir, { recursive: true });

    for (const file of FILES_TO_COPY) {
      const src = path.join(ROOT, file);
      const dest = path.join(target.dir, file);
      copyRecursive(src, dest);
    }

    console.log(`  Done: ${target.name}`);
  }

  console.log("\n Installation complete!");
  console.log("\n Usage:");
  console.log("   Hermes : /skill skill-orchestrator");
  console.log("   Cursor : @skill-orchestrator");
  console.log("   Copilot: @skill-orchestrator");
  console.log("   CLI    : python orchestrator/cli.py\n");
}

install();
