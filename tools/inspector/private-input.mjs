// Feed the official CLI's sensitive flags over a private pipe, outside the OS command line.
import { readFileSync } from "node:fs";

const { authorization, args } = JSON.parse(readFileSync(0, "utf8"));
process.argv.push("--header", "Authorization: " + authorization);
if (args !== null) process.argv.push("--tool-args-json", JSON.stringify(args));
