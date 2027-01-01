// Writes the name and the icon of this copy into Electron's program: Windows takes them from there for its notices.
// To be run again whenever Electron was fetched anew:  node tools-personal/name-electron.mjs
// With a path after it, it writes there and changes nothing else.
import { existsSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const desktop = join(dirname(fileURLToPath(import.meta.url)), "..", "desktop");
const { NtExecutable, NtExecutableResource, Resource, Data } = await import(new URL(`file:///${createRequire(join(desktop, "package.json")).resolve("resedit").replaceAll("\\", "/")}`).href);
const NAME = "Open Maker personale";
const electron = join(desktop, "node_modules", "electron", "dist", "electron.exe");

const program = NtExecutable.from(readFileSync(electron), { ignoreCert: true });
const resources = NtExecutableResource.from(program);
const [about] = Resource.VersionInfo.fromEntries(resources.entries);
for (const language of about.getAllLanguagesForStringValues()) about.setStringValues(language, { ProductName: NAME, FileDescription: NAME });
about.outputToResourceEntries(resources.entries);
const [icon] = Resource.IconGroupEntry.fromEntries(resources.entries);
const ours = Data.IconFile.from(readFileSync(join(desktop, "resources", "personal.ico")));
Resource.IconGroupEntry.replaceIconsForResource(resources.entries, icon.id, icon.lang, ours.icons.map((one) => one.data));
resources.outputResource(program);
const made = Buffer.from(program.generate());

if (process.argv[2]) writeFileSync(process.argv[2], made);
else {
  // A program that is running can't be overwritten, but it can be renamed
  const before = join(dirname(electron), "electron-before.exe");
  if (existsSync(before)) rmSync(before);
  writeFileSync(`${electron}.new`, made);
  renameSync(electron, before);
  renameSync(`${electron}.new`, electron);
}
console.log(`${NAME}: done`);
