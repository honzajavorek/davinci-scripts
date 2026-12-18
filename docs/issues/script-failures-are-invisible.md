# Script failures are invisible

The free Resolve shows no script output (`print` goes nowhere, windows are blocked), and the helper's notifications are the only feedback. Whatever goes wrong before the helper is reached, or after its result comes back, shows nothing.

Silent cases:

- Nothing is selected.
- `ExportMetadata` refuses to write the request (for example if the sandbox doesn't allow the hidden folder).
- A clip has no file.
- The helper is off: Resolve freezes for up to 10 minutes while the script waits, then the timeout line goes nowhere.
- Failures after the result comes back: the OTIO can't be imported, a marker is refused, the cleanup fails.

A possible fix: the script reports a failure through the one channel it has, a request whose name carries an error code (for example `<run>__error__<code>`), and the helper turns it into a notification. It can't help when the helper is off; a shorter wait or a check for the helper could.
