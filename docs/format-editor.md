# Format editor contracts

The Appearance editor owns two draft strings, `panel` and `tooltip`. The native
settings record `clock-formats` stores them together. The former separate format
keys and external help launcher are removed; no migration or alias is provided.
Panel font size remains a separate setting.

## Rendering and validation

Each input and rendered result must contain 1–256 Unicode characters and visible
content on one line. Control characters, surrogates, Unicode line/paragraph
separators and unfinished percent directives are refused. The native adapter
checks both `CinnamonDesktop.WallClock.get_clock_for_format` and
`GLib.DateTime.format`, using the current local timezone and locale. The preview
shows the local panel rendering; remote clocks use their own timezone.

Editing and visible one-second ticks refresh each field independently. A failed
render preserves only that field's last valid result and displays an explanation.
Typing never writes settings. Save revalidates both fields immediately before
passing one snapshot to persistence. A synchronous publication edit remains a
new unsaved draft; successful persistence settles only the submitted snapshot.

## Persistence boundary

`FormatDraft` depends on rendering and persistence callables, without GTK, OS or
storage types. Its persistence port accepts a candidate and expected baseline.
Success means the candidate was stored; an exception leaves that baseline intact.
The native adapter reads the latest settings document, rejects a changed formats
baseline, preserves unrelated keys and schema metadata, then uses Gio file
replacement with the read etag. Input and serialized documents are bounded to
4 MiB; reads use bounded chunks and close the stream on success and failure.

After replacement, the adapter updates Cinnamon's in-memory document and publishes
changed controls. Applet notification is a separate outcome: a notification
failure reports that formats were saved and offers **Refresh applet**, without
rolling back or rewriting the saved pair. A failed replacement leaves the draft
available for a fresh read and retry.

Gio replacement provides local file replacement and optimistic etag conflict
detection. It does not serialize this transaction with every other Cinnamon
writer: a writer racing after the etag check can still win or be overwritten.
This is not a claim of multi-writer serializability or power-loss durability.

## Ownership and acceptance

One widget owns one draft, native wall clock and recurring GLib source. It borrows
the Cinnamon settings handler and registers one removable listener. Destruction
marks the widget closed before removing the source/listener and disposing its
clock. Post-save callbacks check that cutoff before touching controls. Partial
construction performs the same cleanup. The backend retains ownership of its
file monitor; the editor never pauses, replaces or cancels that monitor.

Permanent tests cover independent previews, malformed/boundary inputs, a bounded
300-case input corpus, save revalidation, failed-write retry, external conflicts,
unrelated-setting publication, notification failure, synchronous edits and
destruction during save. The isolated native GTK test constructs the actual
Cinnamon settings pages and exercises real formatters and a private settings
file. Full cross-surface accessibility and theme acceptance remains in T1180;
the complete searchable format reference remains in T1181.
