# Isolate the input image in the stop comparison

The original 85 stop digests differ across both machines, including all integer positions. All four rendering paths agree on each machine. Test whether the R8 input to the renderer accounts for the difference.

1. Keep the existing card test, offsets, Dream library, Metal library and host rendering sources fixed. In a disposable diagnostic copy, record the 256 × 192 grayscale bitmap immediately after Core Text draws the test atlas and before packing or upload. Require all initializations on the same run to agree and a fresh run on each machine to reproduce its own unmodified report.
2. Compare the two raw bitmaps locally. Record just their hashes, number of different coverage bytes, largest absolute difference and counts of affected rows and cells. Do not commit either bitmap.
3. Repeat on both GPUs, exchanging **only** the bitmap at that same point before packing. Keep the local font draw and all later renderer operations. Compare each full numeric report, including all image hashes, with the original on the machine that supplied the bitmap. A match in both directions attributes the observed difference for these frames to the supplied coverage. If they differ, investigate the first mismatch. This is a rendering diagnostic. It does not identify which font, Core Text or system setting produced the input difference.

Run the following on each Mac in a built repository or linked kit. Keep the two masks in private temporary storage on your own Macs. The tool contains no transfer or network code. The second invocation needs the other Mac’s local diagnostic output at `build/reference.r8`. Outputs go to new files. Remove the private bitmaps after comparing the reports. Only checksums and aggregate differences belong in a public result.

```sh
./floor/check.sh --stops <floor/stop-offsets.txt >build/native.csv
./floor/atlas.sh capture build/local.r8 >build/captured.csv
cmp build/native.csv build/captured.csv
shasum -a 256 build/local.r8
./floor/atlas.sh apply build/reference.r8 >build/swap.csv
shasum -a 256 build/native.csv build/swap.csv
```

Compare the native report from each Mac to the other Mac's swap report. All runs require Metal 4 and use GPU waits only for the offline readback.
