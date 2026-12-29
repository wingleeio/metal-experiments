# Does the high startup peak follow the first GPU command?

The [preparation experiment](../peak/README.md) found a graphics ledger increase around the first worker paint. Test four paths from the same Dream source, using the same glyph masks, colors and dictionary. All must produce the same Metal textures. Use the original full set of 1,215 GPU readbacks to reject any change in the output. Do not use saved scene pixels or train a correction table from output.

* D is the one-period GPU paint on the one-slot queue.
* L expands the worker's dictionary on the CPU with the same library and pipeline setup.
* S does that expansion without loading a shader library or creating queues for paint.
* T streams the rows into the two passes of the index builder, avoiding a full temporary image.

The CPU path is specific to already opaque integer rows and our uncompressed R8 masks. Use half-precision arithmetic for the original mask compositing. Keep the original Q16 interpolation on the bank. Require exact identity to D, including at integer origins and across seams. Reject unsupported layouts. Count work even if an arm fails.

Use eight balanced blocks of fresh processes. Measure ready time and footprint, lifetime peak and graphics memory. Traverse the replay as a producer, then add a real GPU blit reading a leased bank and writing a private output. Record CPU, wall, GPU and memory again. Keep consumer cost separate. Report whether delaying the first command just moves the spike to a later point. No new claims about pressure, display, frame deadlines, device power or process energy from a startup test.
