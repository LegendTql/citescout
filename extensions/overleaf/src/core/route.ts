/** The pages of the Overleaf editor (`/project/<24 hex>`); the project list at `/project` and everything else is not ours. */
export const isEditorPath = (pathname: string): boolean => /^\/project\/[0-9a-f]{24}(\/|$)/.test(pathname);
