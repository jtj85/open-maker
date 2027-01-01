import type { MenuItemConstructorOptions } from "electron";
import { sayer, type Words } from "../../web/src/lang/say.ts";

/** The language that the page was put into. What the window itself says follows it: its questions, its menus, and the page before the page. */
export type Language = "en" | "it";

const IT: Words = {
  same: {
    // questions
    "Something is still being drawn.": "C’è ancora un disegno in corso.",
    "If you quit now, it stops.": "Se esci adesso, si ferma.",
    "Every finished version stays.": "Ogni versione finita resta.",
    "Keep going": "Continua",
    "Stop and quit": "Ferma ed esci",
    "Your designs are as they were.": "I tuoi progetti sono come prima.",
    "Open Maker did not start in time.": "Open Maker non è partito in tempo.",
    "Open Maker ended while it started.": "Open Maker si è chiuso mentre partiva.",
    "Open Maker was asked to end while it started.": "A Open Maker è stato chiesto di chiudersi mentre partiva.",
    "Choose a folder": "Scegli una cartella",
    "Choose": "Scegli",
    // menus
    "Settings…": "Impostazioni…",
    "Downloading a new version…": "Scarico una nuova versione…",
    "Check for updates…": "Cerca aggiornamenti…",
    "Get the newest version…": "Scarica la versione più recente…",
    "Show the log": "Mostra il registro",
    "File": "File",
    "New design": "Nuovo progetto",
    "My projects": "I miei progetti",
    "Show the folder in Explorer": "Mostra la cartella in Esplora file",
    "Show the folder": "Mostra la cartella",
    "View": "Visualizza",
    "Show or fold the list": "Mostra o chiudi l’elenco",
    "Zoom in": "Ingrandisci",
    "Zoom out": "Rimpicciolisci",
    "Actual size": "Dimensione normale",
    "Load the page again": "Ricarica la pagina",
    // the page before the page
    "Open Maker is starting": "Open Maker si sta avviando",
    "The first time after an install this can take a minute: your computer looks at every file once.": "La prima volta dopo un’installazione può volerci un minuto: il computer controlla ogni file una volta.",
    "Getting Open Maker ready": "Preparo Open Maker",
    "This happens once and takes a minute or two. Nothing is fetched from the internet: it is all in this app.": "Succede una volta sola e richiede un minuto o due. Non si scarica niente da internet: è già tutto in questa app.",
    "Then it draws something small, to see whether that works on your computer.": "Poi disegna qualcosa di piccolo, per vedere se funziona sul tuo computer.",
    "This Open Maker needs a newer app.": "Questo Open Maker ha bisogno di un’app più recente.",
    "It was brought up to date in the Terminal. Your designs are as they were.": "È stato aggiornato dal terminale. I tuoi progetti sono come prima.",
    "Get the new app": "Scarica la nuova app",
    "Try again": "Riprova",
    "Open Maker didn’t start.": "Open Maker non è partito.",
    "Your designs are safe in their folder. If it happens again, the log says more.": "I tuoi progetti sono al sicuro nella loro cartella. Se succede ancora, il registro dice di più.",
    "Look for a new app": "Cerca una nuova app",
    "Open Maker stopped.": "Open Maker si è fermato.",
    "Every finished version of your designs is saved.": "Ogni versione finita dei tuoi progetti è salvata.",
    "Start it again": "Avvialo di nuovo",
  },
  like: {
    "“{0}” isn’t finished.": "“{0}” non è finito.",
    "Restart to update to Open Maker {0}": "Riavvia per passare a Open Maker {0}",
    "Open Maker {0} did not start on this computer": "Open Maker {0} non è partito su questo computer",
    "Open Maker is back at {0}.": "Open Maker è tornato alla {0}.",
  },
};

/** What the system's own menu items are called. Electron only knows them in English. */
const ROLES: Record<string, string> = {
  undo: "Annulla", redo: "Ripeti", cut: "Taglia", copy: "Copia", paste: "Incolla", delete: "Elimina", selectAll: "Seleziona tutto",
  quit: "Esci", togglefullscreen: "Schermo intero", minimize: "Riduci a icona", close: "Chiudi", help: "Aiuto",
};
const some = (...roles: string[]) => roles.map((role) => (role ? { role } : { type: "separator" }) as MenuItemConstructorOptions);
const WHOLE: Record<string, MenuItemConstructorOptions> = {
  editMenu: { label: "Modifica", submenu: some("undo", "redo", "", "cut", "copy", "paste", "delete", "", "selectAll") },
  windowMenu: { label: "Finestra", submenu: some("minimize", "close") },
};

const italian = sayer(IT);

export const inWords = (language: Language, text: string) => (language === "it" ? italian(text) : text);

export function menuInWords(language: Language, items: MenuItemConstructorOptions[]): MenuItemConstructorOptions[] {
  if (language === "en") return items;
  return items.map((item) => {
    const one = WHOLE[item.role ?? ""] ?? item;
    const label = one.label ? italian(one.label) : ROLES[one.role ?? ""];
    return { ...one, ...(label ? { label } : {}), ...(Array.isArray(one.submenu) ? { submenu: menuInWords(language, one.submenu) } : {}) };
  });
}
