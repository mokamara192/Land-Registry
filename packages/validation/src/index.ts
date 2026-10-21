/**
 * SL-DLRBVP shared client-side validation schemas.
 *
 * IMPORTANT: these mirror the server's Pydantic models for fast user feedback.
 * They are NOT the security boundary. The API validates every request
 * independently and its result always wins.
 */

export * from './health';
