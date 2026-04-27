import { log, logErr } from "$lib/debug";
try { log("dialog.index.top", "barrel module begin", () => ({})); } catch (e) { try { logErr("dialog.index.top", "failed", e); } catch {} }
import Root from "./dialog.svelte";
try { log("dialog.index.import", "Root imported", () => ({ typeofRoot: typeof Root })); } catch (e) { try { logErr("dialog.index.import", "Root failed", e); } catch {} }
import Portal from "./dialog-portal.svelte";
try { log("dialog.index.import", "Portal imported", () => ({ typeofPortal: typeof Portal })); } catch (e) { try { logErr("dialog.index.import", "Portal failed", e); } catch {} }
import Title from "./dialog-title.svelte";
try { log("dialog.index.import", "Title imported", () => ({ typeofTitle: typeof Title })); } catch (e) { try { logErr("dialog.index.import", "Title failed", e); } catch {} }
import Footer from "./dialog-footer.svelte";
try { log("dialog.index.import", "Footer imported", () => ({ typeofFooter: typeof Footer })); } catch (e) { try { logErr("dialog.index.import", "Footer failed", e); } catch {} }
import Header from "./dialog-header.svelte";
try { log("dialog.index.import", "Header imported", () => ({ typeofHeader: typeof Header })); } catch (e) { try { logErr("dialog.index.import", "Header failed", e); } catch {} }
import Overlay from "./dialog-overlay.svelte";
try { log("dialog.index.import", "Overlay imported", () => ({ typeofOverlay: typeof Overlay })); } catch (e) { try { logErr("dialog.index.import", "Overlay failed", e); } catch {} }
import Content from "./dialog-content.svelte";
try { log("dialog.index.import", "Content imported", () => ({ typeofContent: typeof Content })); } catch (e) { try { logErr("dialog.index.import", "Content failed", e); } catch {} }
import Description from "./dialog-description.svelte";
try { log("dialog.index.import", "Description imported", () => ({ typeofDescription: typeof Description })); } catch (e) { try { logErr("dialog.index.import", "Description failed", e); } catch {} }
import Trigger from "./dialog-trigger.svelte";
try { log("dialog.index.import", "Trigger imported", () => ({ typeofTrigger: typeof Trigger })); } catch (e) { try { logErr("dialog.index.import", "Trigger failed", e); } catch {} }
import Close from "./dialog-close.svelte";
try { log("dialog.index.import", "Close imported", () => ({ typeofClose: typeof Close })); } catch (e) { try { logErr("dialog.index.import", "Close failed", e); } catch {} }

export {
	Root,
	Title,
	Portal,
	Footer,
	Header,
	Trigger,
	Overlay,
	Content,
	Description,
	Close,
	//
	Root as Dialog,
	Title as DialogTitle,
	Portal as DialogPortal,
	Footer as DialogFooter,
	Header as DialogHeader,
	Trigger as DialogTrigger,
	Overlay as DialogOverlay,
	Content as DialogContent,
	Description as DialogDescription,
	Close as DialogClose,
};

try { log("dialog.index.loaded", "barrel module loaded", () => ({ exports: ["Root","Title","Portal","Footer","Header","Trigger","Overlay","Content","Description","Close"] })); } catch (e) { try { logErr("dialog.index.loaded", "failed", e); } catch {} }
