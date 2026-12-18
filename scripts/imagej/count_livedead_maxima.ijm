// count_livedead_maxima.ijm - count intensity maxima (clump-resolved) in one fluorescence channel
// argfile (UTF-8, 4 lines):
//   line1 = inputDir   line2 = outputCSV   line3 = prominence (intensity units)   line4 = channel: g or r
// For each .tif: open, strip scale, split RGB channels, keep the named channel,
// Find Maxima (output=Point Selection) with the given prominence, count the points.
// Designed for clumped fields where touching cells are above the Analyse-Particles size limit.
s = File.openAsString(getArgument());
lines = split(s, "\n");
dir = replace(lines[0], "\r", "");
out = replace(lines[1], "\r", "");
prom = trim(replace(lines[2], "\r", ""));
ch = toLowerCase(trim(replace(lines[3], "\r", "")));
if (!endsWith(dir, "/") && !endsWith(dir, "\\")) dir = dir + "/";

if (ch == "r") suffix = " (red)"; else suffix = " (green)";

File.append("filename,channel,prominence,peaks", out);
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
  np = 0;
  if (selectionType() != -1) {
    getSelectionCoordinates(xp, yp);
    np = xp.length;
  }
  File.append(f + "," + ch + "," + prom + "," + np, out);
  for (k = 0; k < 20; k++) { if (nImages == 0) break; close(); }
}
print("MAXIMA DONE: " + list.length);
exit();
