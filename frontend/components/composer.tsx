// The message input, its disclaimer, and the send/stop control. Presentational: it reports
// what the user typed and when they submitted or cancelled, and knows nothing about
// streaming. The disclaimer lives here because this is where the user commits to a question
// (design doc 10, item 3).
interface Props {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  isStreaming: boolean;
  disabled: boolean;
}

export function Composer({
  value,
  onChange,
  onSubmit,
  onStop,
  isStreaming,
  disabled,
}: Props) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
      className="border-t border-black/10 p-4 dark:border-white/10"
    >
      <p className="pb-2 text-center text-[11px] text-black/40 dark:text-white/40">
        FinMentor 提供的是理財觀念教學，非投資建議。
      </p>
      <div className="flex gap-2">
        <input
          value={value}
          onChange={(e) => onChange(e.target.value)}
          disabled={disabled}
          placeholder={disabled ? "先選擇或建立一個對話" : "輸入你的問題…"}
          className="flex-1 rounded-full border border-black/15 bg-transparent px-4 py-2 outline-none focus:border-blue-500 disabled:opacity-50 dark:border-white/20"
        />
        {isStreaming ? (
          <button
            type="button"
            onClick={onStop}
            className="rounded-full bg-black/10 px-5 py-2 font-medium dark:bg-white/15"
          >
            停止
          </button>
        ) : (
          <button
            type="submit"
            disabled={!value.trim() || disabled}
            className="rounded-full bg-blue-600 px-5 py-2 font-medium text-white disabled:opacity-40"
          >
            送出
          </button>
        )}
      </div>
    </form>
  );
}
