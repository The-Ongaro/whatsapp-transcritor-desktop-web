// `npm run setup`: confere o Python 3.12, cria server\.venv e instala as dependências.

const { spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");
const { VENV_PYTHON, missingModules } = require("./check");

const ROOT = path.join(__dirname, "..");
const VENV_DIR = path.join(ROOT, "server", ".venv");
const REQUIREMENTS = path.join(ROOT, "server", "requirements.txt");
const REQUIRED_VERSION = "3.12";

function fail(title, lines = []) {
  const bar = "=".repeat(70);
  console.error(`\n${bar}\n  ERRO: ${title}\n${bar}`);
  for (const line of lines) console.error(`  ${line}`);
  console.error(`${bar}\n`);
  process.exit(1);
}

function step(msg) {
  console.log(`\n>> ${msg}`);
}

// Versão "X.Y" do Python, ou null se o comando não existir / não funcionar.
// (No Windows, o "python" da Microsoft Store é só um atalho que falha aqui.)
function pythonVersion(cmd, args = []) {
  const r = spawnSync(cmd, [...args, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"], {
    encoding: "utf8",
  });
  if (r.error || r.status !== 0) return null;
  return r.stdout.trim();
}

function findPython() {
  const candidates = [
    { cmd: "py", args: [`-${REQUIRED_VERSION}`] },
    { cmd: "python", args: [] },
    { cmd: "python3", args: [] },
  ];
  const found = [];
  for (const c of candidates) {
    const v = pythonVersion(c.cmd, c.args);
    if (v === REQUIRED_VERSION) return c;
    if (v) found.push(`${c.cmd} -> Python ${v}`);
  }
  fail(`Python ${REQUIRED_VERSION} não foi encontrado.`, [
    found.length ? `Encontrei: ${found.join("; ")}` : "Nenhum Python foi encontrado no PATH.",
    "",
    `1. Baixe o Python ${REQUIRED_VERSION} em https://www.python.org/downloads/`,
    '2. Na instalação, marque "Add python.exe to PATH".',
    "3. Feche e abra o terminal de novo e rode: npm run setup",
  ]);
}

function run(cmd, args, what) {
  const r = spawnSync(cmd, args, { stdio: "inherit" });
  if (r.error || r.status !== 0) {
    fail(`falhou ao ${what}.`, [
      "Veja as mensagens acima. Causas comuns: sem internet, antivírus bloqueando,",
      "ou pouco espaço em disco. Depois de resolver, rode de novo: npm run setup",
    ]);
  }
}

function main() {
  if (process.platform !== "win32") fail("este projeto só funciona no Windows.");

  step(`Procurando o Python ${REQUIRED_VERSION}...`);
  const py = findPython();
  console.log(`   OK: ${[py.cmd, ...py.args].join(" ")}`);

  if (fs.existsSync(VENV_DIR) && pythonVersion(VENV_PYTHON) !== REQUIRED_VERSION) {
    step("Ambiente antigo ou corrompido em server\\.venv. Recriando...");
    fs.rmSync(VENV_DIR, { recursive: true, force: true });
  }

  if (!fs.existsSync(VENV_PYTHON)) {
    step("Criando o ambiente Python em server\\.venv...");
    run(py.cmd, [...py.args, "-m", "venv", VENV_DIR], "criar o ambiente Python");
  }

  step("Instalando as dependências (pode levar alguns minutos)...");
  run(VENV_PYTHON, ["-m", "pip", "install", "--disable-pip-version-check", "-r", REQUIREMENTS],
    "instalar as dependências");

  step("Conferindo a instalação...");
  const missing = missingModules(VENV_PYTHON);
  if (missing === null || missing.length > 0) {
    fail("a instalação terminou, mas faltam pacotes.", [
      missing ? `Pacotes faltando: ${missing.join(", ")}` : "O Python do ambiente não respondeu.",
      "Rode de novo: npm run setup",
    ]);
  }

  console.log("\n" + "=".repeat(70));
  console.log("  Instalação concluída!");
  console.log("");
  console.log("  Para ligar o servidor:  npm start");
  console.log("  Na primeira vez, o modelo do Whisper (~1,5 GB) será baixado.");
  console.log("=".repeat(70) + "\n");
}

main();
