// managed-by: flights
// Written by flights' opencode_setup, which rewrites it at each update and removes it with `uninstall`; edits are lost.
import { spawn } from "node:child_process"
import { existsSync, readFileSync } from "node:fs"
import { homedir } from "node:os"
import { join } from "node:path"

const RULES = ${RULES}
const SETUP = ${SETUP}

// An entry that is a pattern, an address or an absent file carries no rule engine-sync compiled.
const read = (entry) => {
  try {
    return readFileSync(entry.startsWith("~/") ? join(homedir(), entry.slice(2)) : entry, "utf8")
  } catch {
    return ""
  }
}

// Detached: the update outlives a short `opencode run`, and no start waits for it. It logs its own failures.
const update = (client) => {
  const said = (error) =>
    client.app.log({ body: { service: "flights", level: "error", message: `flights update not started: ${error.message}` } }).catch(() => {})
  // python3 would say it to nobody: its output is dropped.
  if (!existsSync(SETUP)) return said(new Error(SETUP + " is missing: run flights' OpenCode install command again"))
  try {
    spawn("python3", ["-I", "-B", SETUP, "update"], { detached: true, stdio: "ignore" }).on("error", said).unref()
  } catch (error) {
    said(error)
  }
}

export const Flights = async ({ client }) => ({
  config: async (config) => {
    const entries = config.instructions ?? []
    const given = entries.map(read).join("\n")
    config.instructions = [...entries, ...RULES.filter((rule) => !new RegExp(rule.carried).test(given)).map((rule) => rule.path)]
    update(client)
  },
})
