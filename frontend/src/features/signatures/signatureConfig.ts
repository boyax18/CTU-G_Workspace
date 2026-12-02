/** MT-04 "My signature": client visibility only. Django's default-off WORKSPACE_SIGNATURES_ENABLED switch and the
 * exact clearance.signatures.self.manage permission (never a role name) decide every request. */
export const SIGNATURES_ENABLED: boolean = import.meta.env?.VITE_WORKSPACE_SIGNATURES_ENABLED === '1';
export const SIGNATURES_ROOT = '/api/v1/signatures/';
export const SIGNATURE_MANAGE_CODE = 'clearance.signatures.self.manage';

/** The server's limits (apps/signatures/png.py); the server re-validates every image. */
export const SIGNATURE_LIMITS = { maxBytes: 300_000, minWidth: 60, maxWidth: 1000, minHeight: 20, maxHeight: 400 } as const;
/** Uploads larger than this are refused before decoding (the stored PNG is re-encoded and much smaller). */
export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
