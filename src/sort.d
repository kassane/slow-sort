// Reads lines from stdin, sorts them with std.algorithm.sort, writes them to stdout.
// Like the C++ and Zig versions it slurps the whole input into one buffer and hands
// Phobos zero-copy line slices to sort, so the timing reflects the sort itself rather
// than per-line allocation and printing.
import std.algorithm : sort;
import std.stdio : stdin, stdout;

/++
Reads all of standard input into a freshly allocated buffer, growing it by
doubling as needed. A read error propagates (as `File.rawRead` raises).
+/
private char[] slurpStdin()
{
    size_t cap = 1 << 26; // start at 64 MiB
    auto buf = new char[cap];
    size_t len = 0;
    for (;;)
    {
        if (len == cap)
        {
            cap *= 2;
            auto bigger = new char[cap];
            bigger[0 .. len] = buf[0 .. len];
            buf = bigger;
        }
        auto got = stdin.rawRead(buf[len .. cap]);
        if (!got.length)
            break; // end of input
        len += got.length;
    }
    return buf[0 .. len];
}

/++
Splits `text` at each `'\n'` into zero-copy slices; the slices alias `text`, which
must therefore outlive them. A trailing newline does not produce a final empty line,
matching `byLineCopy`.
+/
private char[][] splitLines(char[] text)
{
    size_t count = 0;
    foreach (c; text)
        if (c == '\n')
            ++count;
    if (text.length && text[$ - 1] != '\n')
        ++count; // a final line without its own newline

    auto lines = new char[][count];
    size_t k = 0, start = 0;
    foreach (i, c; text)
    {
        if (c == '\n')
        {
            lines[k++] = text[start .. i];
            start = i + 1;
        }
    }
    if (start < text.length)
        lines[k] = text[start .. $];
    return lines;
}

void main()
{
    auto data = slurpStdin();
    auto lines = splitLines(data);

    // The algorithm under test: Phobos' introsort, applied in place.
    lines.sort;

    // Write the sorted lines back out through a single buffered write.
    immutable total = !data.length || data[$ - 1] == '\n' ? data.length : data.length + 1;
    auto outBuf = new char[total];
    size_t w = 0;
    foreach (line; lines)
    {
        outBuf[w .. w + line.length] = line;
        w += line.length;
        outBuf[w++] = '\n';
    }
    stdout.rawWrite(outBuf);
}
