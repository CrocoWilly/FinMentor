// Shown under an assistant answer that the course material does not cover. The absence of
// a citation list is too quiet a signal on its own: a student who does not already know
// citations exist cannot tell a grounded answer from the model's general knowledge.
export function GroundingNotice() {
  return (
    <p className="mt-2 border-t border-amber-500/30 pt-2 text-[11px] text-amber-700 dark:text-amber-400">
      這部分不在課程教材中，以下為一般財經知識，請自行查證。
    </p>
  );
}
