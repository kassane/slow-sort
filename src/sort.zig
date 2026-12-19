// Reads lines from stdin, sorts them with std.sort.pdq, writes them to stdout.
const std = @import("std");
const Io = std.Io;

fn lessThan(_: void, a: []const u8, b: []const u8) bool {
    return std.mem.lessThan(u8, a, b);
}

pub fn main(init: std.process.Init) !void {
    // The input lines and the line index live for the whole process.
    const gpa = init.arena.allocator();
    const io = init.io;

    var stdin_buffer: [256 * 1024]u8 = undefined;
    var stdin_reader: Io.File.Reader = .init(.stdin(), io, &stdin_buffer);
    var data = try stdin_reader.interface.allocRemaining(gpa, .unlimited);
    if (data.len > 0 and data[data.len - 1] == '\n') data = data[0 .. data.len - 1];

    var lines: std.ArrayList([]const u8) = .empty;
    if (data.len > 0) {
        var it = std.mem.splitScalar(u8, data, '\n');
        while (it.next()) |line| try lines.append(gpa, line);
    }

    std.sort.pdq([]const u8, lines.items, {}, lessThan);

    var stdout_buffer: [256 * 1024]u8 = undefined;
    var stdout_file_writer: Io.File.Writer = .init(.stdout(), io, &stdout_buffer);
    const stdout_writer = &stdout_file_writer.interface;
    for (lines.items) |line| {
        try stdout_writer.writeAll(line);
        try stdout_writer.writeByte('\n');
    }
    try stdout_writer.flush();
}
