// livedead_maxima_coords.ijm - export Find Maxima peak coordinates for one fluorescence channel
// argfile (UTF-8, 4 lines):
//   line1 = inputDir   line2 = outputCSV (filename,x,y per peak)   line3 = prominence
//   line4 = channel: g (green, default) or r (red)
// After splitting RGB the named channel window is kept ("<title> (green)" / "<title> (red)").
// Used for the clump-split count: peaks that fall inside a connected region > 500 px are counted
// instead of treating the whole region as one object.
s = File.openAsString(getArgument());
lines = split(s, "\n");
dir = replace(lines[0], "\r", "");
out = replace(lines[1], "\r", "");
prom = trim(replace(lines[2], "\r", ""));
ch = "g";
if (lines.length >= 4) ch = toLowerCase(trim(replace(lines[3], "\r", "")));
if (!endsWith(dir, "/") && !endsWith(dir, "\\")) dir = dir + "/";
if (ch == "r") suffix = " (red)"; else suffix = " (green)";

list = getFileList(dir);
for (i = 0; i < list.length; i++) {
  f = list[i];
  if (!endsWith(toLowerCase(f), ".tif")) continue;
  low = toLowerCase(f);
  if (ch == "g" && indexOf(low, "-r") >= 0) continue;
  if (ch == "r" && indexOf(low, "-g") >= 0) continue;
  open(dir + f);
  run("Set Scale...", "distance=0 known=0 pixel");
  title = getTitle();
  if (bitDepth() == 24) {
    run("Split Channels");
    selectWindow(title + suffix);
    if (suffix != " (red)") { c1 = title + " (red)"; if (isOpen(c1)) { selectWindow(c1); close(); } }
    if (suffix != " (green)") { c1 = title + " (green)"; if (isOpen(c1)) { selectWindow(c1); close(); } }
    c2 = title + " (blue)"; if (isOpen(c2)) { selectWindow(c2); close(); }
  }
  run("Find Maxima...", "prominence=" + prom + " output=[Point Selection]");
  sb = "";
  if (selectionType() != -1) {
    getSelectionCoordinates(xp, yp);
    for (j = 0; j < xp.length; j++) sb = sb + f + "," + xp[j] + "," + yp[j] + "\n";
  }
  if (lengthOf(sb) > 0) File.append(sb, out);
  for (k = 0; k < 20; k++) { if (nImages == 0) break; close(); }
}
print("MAXIMA COORDS DONE: " + list.length);
exit();
