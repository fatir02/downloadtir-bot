/* global importScripts, Module */
const ready = new Promise((resolve, reject) => {
  self.Module = { onRuntimeInitialized: resolve, onAbort: reject };
  importScripts("vibra.js");
});
self.onmessage = async ({ data }) => {
  try {
    await ready;
    const bytes = new Uint8Array(data.pcm);
    const ptr = Module._malloc(bytes.length);
    let signature;
    try {
      Module.HEAPU8.set(bytes, ptr);
      signature = Module._GetFloatPcmSignature(ptr, bytes.length, data.rate, 32, 1);
      if (!signature) throw Error();
      const uri = Module.ccall("GetFingerprint", "string", ["number"], [signature]);
      self.postMessage({ uri, samplems: Module._GetSampleMs(signature) });
    } finally {
      if (signature) Module._FreeFingerprint?.(signature);
      Module._free(ptr);
    }
  } catch {
    self.postMessage({ error: "Sidik audio gagal dibuat." });
  }
};
