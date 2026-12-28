import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom has no dialogs or layout. Real behaviour is covered by the browser tests.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true; };
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false; };
Element.prototype.scrollIntoView ??= () => {};
window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })) as never;
afterEach(() => { cleanup(); localStorage.clear(); });
