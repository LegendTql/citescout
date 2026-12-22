// vsce 2.x pulls in undici, which needs a global `File` (Node >= 20). Harmless on newer Node.
if (typeof globalThis.File === "undefined") globalThis.File = require("node:buffer").File;
