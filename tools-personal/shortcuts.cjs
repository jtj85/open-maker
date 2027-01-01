// Writes the three shortcuts of this copy. From `desktop`:  electron.exe ../tools-personal/shortcuts.cjs <a folder for its own data> <the folder desktop>
// The folder, the description and the last code are what Electron expects. With others it writes the one in the Start menu anew, without the rest.
const { app, shell } = require("electron"); const { join } = require("path");
app.setPath("userData", process.argv[2]);
const root = process.argv[3], home = process.env.USERPROFILE;
app.whenReady().then(() => {
  for (const where of [join(home, "Desktop"), join(home, "Documents", "Stampante_3d"), join(process.env.APPDATA, "Microsoft", "Windows", "Start Menu", "Programs")]) {
    const file = join(where, "Open Maker personale.lnk");
    const ok = shell.writeShortcutLink(file, "replace", { target: join(root, "node_modules", "electron", "dist", "electron.exe"), args: `"${root}"`, cwd: join(root, "node_modules", "electron", "dist"), icon: join(root, "resources", "personal.ico"), iconIndex: 0, description: "Open Maker personale", appUserModelId: "personale.openmaker", toastActivatorClsid: "{6E0B5C52-3C1B-4B0E-9D0A-7C5A1F0E4B31}" });
    const l = shell.readShortcutLink(file); console.log(ok, l.appUserModelId, "|", l.args, "|", l.icon, "|", where);
  }
  app.exit(0);
});
