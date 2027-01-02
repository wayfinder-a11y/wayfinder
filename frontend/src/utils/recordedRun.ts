/** All messages of one real audit, with the time of each message in milliseconds. */
export interface RecordedRun {
  recorded_on: string;
  messages: [number, { type: string }][];
}

const RECORDING_URL = "/recordings/story.json.gz";

export async function loadRecordedRun(): Promise<RecordedRun> {
  const answer = await fetch(RECORDING_URL);
  if (!answer.ok || !answer.body) throw new Error("no recording");
  // Some servers unpack the file for the browser, and others send it as it is
  const bytes = new Uint8Array(await answer.arrayBuffer());
  const packed = bytes[0] === 0x1f && bytes[1] === 0x8b;
  const body = new Blob([bytes]).stream();
  return new Response(packed ? body.pipeThrough(new DecompressionStream("gzip")) : body).json();
}

export const recordedDate = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
