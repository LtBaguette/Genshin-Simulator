// Runs the Python simulator in the background, so the page stays usable. app.js starts it when someone presses
// Simulate, and sends {id, setup, row, runs}, or null to stop. It answers with one message per fight.
const VERSION = "314.0.8", CDN = `https://cdn.jsdelivr.net/pyodide/v${VERSION}/full/`;
// Python itself, compiled for browsers (https://pyodide.org). The browser refuses a file that doesn't match its hash.
const FILES = {
  "pyodide.mjs": "sha384-VR+eYp8LZKGhhQ7Nql3TONJIMizM0VRxz87k6V7IyuQHElicjy7ULmkOuB2LFR3b",
  "pyodide.asm.mjs": "sha384-zZV4ZBUhsbFzcmaHqwfipWI/BS8YH7Duesu1Rrtyx1HRqFAyz+Mt/HRiMtNyWdwU",
  "pyodide.asm.wasm": "sha384-L3e25SSwmf8Q0I8qcgGD/PNkK1wyivO8lWFSko3xXQZ8uLNcYkZXJlX8LU3oVH/o",
  "python_stdlib.zip": "sha384-ShW1Tjb4ytDLumQGuwRa/PTLxHcN6agBzp2wIRZSJNK8tEt2QMRDnG69N58KhHqM"};

async function get(url, options) {
  const answer = await fetch(url, options); if (!answer.ok) throw new Error(`${url}: ${answer.status}`);
  return answer;
}
async function start() {
  const names = Object.keys(FILES), [own, ...answers] = await Promise.all([get("simulator.zip"), ...names.map(name => get(CDN + name, {integrity: FILES[name]}))]);
  const files = Object.fromEntries(names.map((name, i) => [name, answers[i]])), archive = await own.arrayBuffer();
  const module = async name => import(URL.createObjectURL(new Blob([await files[name].text()], {type: "text/javascript"})));
  // Pyodide asks for the other two files itself. It gets the checked ones, and can't load anything else.
  self.fetch = async url => { const file = files[String(url).split("/").pop()]; if (!file) throw new Error("unexpected download: " + url); return file; };
  const python = await (await module("pyodide.mjs")).loadPyodide({indexURL: CDN, createPyodideModule: (await module("pyodide.asm.mjs")).default,
    lockFileContents: {info: {abi_version: "2026_0", arch: "wasm32", platform: "emscripten_5_0_3", python: "3.14.2"}, packages: {}}});
  python.unpackArchive(archive, "zip", {extractDir: "/simulator"});
  python.runPython("import sys; sys.path.insert(0, '/simulator'); import custom");
  return python.pyimport("custom");
}

let ready, latest;
onmessage = async ({data: job}) => {
  latest = job; if (!job) return;
  const say = message => postMessage({id: job.id, ...message});
  let custom;
  try { custom = await (ready ||= start()); } catch (error) { ready = null; return say({failed: String(error)}); }
  try {
    for (let number = 1; number <= job.runs && latest === job; number++) {
      const answer = JSON.parse(custom.fight(JSON.stringify(job), number)); say(answer);
      if (answer.error) return;
      await new Promise(next => setTimeout(next));                     // lets a stop message in
    }
  } catch (error) { say({crashed: String(error)}); }
};
