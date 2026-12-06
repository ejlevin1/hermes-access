// Browser side effects behind one object so tests can spy on them (jsdom cannot reload).
export const browser = {
  reload(): void {
    window.location.reload();
  },
};
