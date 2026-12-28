// Roda automaticamente antes de `npm start` e `npm run app` (hooks prestart/preapp).
// Confere se o ambiente Python foi instalado e explica o que fazer se não foi.

const { spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const ROOT = path.join(__dirname, "..");
const VENV_PYTHON = path.join(ROOT, "server", ".venv", "Scripts", "python.exe");
const REQUIRED_MODULES = ["faster_whisper", "fastapi", "uvicorn", "av", "numpy", "pyaudiowpatch"];

function fail(title, lines) {
  const bar = "=".repeat(70);
  console.error(`\n${bar}\n  ERRO: ${title}\n${bar}`);
  for (const line of lines) console.error(`  ${line}`);
  console.error(`${bar}\n`);
  process.exit(1);
}

// Devolve a lista de módulos que não estão instalados no Python indicado.
function missingModules(python) {
  const code =
    "import importlib.util, sys; " +
    "print(','.join(m for m in sys.argv[1:] if importlib.util.find_spec(m) is None))";
  const r = spawnSync(python, ["-c", code, ...REQUIRED_MODULES], { encoding: "utf8" });
  if (r.status !== 0) return null;
  return r.stdout.trim().split(",").filter(Boolean);
}

function main() {
  if (process.platform !== "win32") {
    fail("este projeto só funciona no Windows.", []);
  }

  if (!fs.existsSync(VENV_PYTHON)) {
    fail("o ambiente Python ainda não foi instalado.", [
      "Isso é normal na primeira vez, depois de baixar o projeto do GitHub.",
      "",
      "Rode uma vez, nesta pasta:",
      "",
      "    npm run setup",
      "",
      "Depois rode de novo o comando que você tentou usar.",
    ]);
  }

  const missing = missingModules(VENV_PYTHON);
  if (missing === null) {
    fail("o ambiente Python em server\\.venv está corrompido.", [
      "Isso acontece, por exemplo, se o Python foi desinstalado ou atualizado.",
      "",
      "Para reinstalar, rode:",
      "",
      "    npm run setup",
    ]);
  }
  if (missing.length > 0) {
    fail("a instalação está incompleta.", [
      `Pacotes faltando: ${missing.join(", ")}`,
      "",
      "Provavelmente o `npm run setup` foi interrompido. Rode de novo:",
      "",
      "    npm run setup",
    ]);
  }
}

if (require.main === module) main();

module.exports = { VENV_PYTHON, missingModules };
