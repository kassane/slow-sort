import std.stdio;
import std.algorithm;
import std.array;

void main() {
    stdin.byLineCopy
         .array
         .sort
         .each!writeln;
}