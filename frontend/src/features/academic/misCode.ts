/** Workspace format for new codes. The server and MySQL decide semester uniqueness. */
export const MIS_CODE_RULE = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,18}[A-Za-z0-9])?$/;

/** Trim the Unicode White_Space set used by the server while preserving the identifier itself. */
export const normalizeMis = (value: string) => value.replace(/^\p{White_Space}+|\p{White_Space}+$/gu, '');

/** Historical values can be read and corrected even if they fail the current format. */
export const isRecordedMisCode = (value: unknown): value is string =>
  typeof value === 'string' && value.length > 0 && [...value].length <= 20;
