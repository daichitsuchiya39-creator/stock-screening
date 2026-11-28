interface DisclaimerProps {
  /** データの出典 */
  source?: string;
  /** データの遅延・更新タイミングに関する説明 */
  delay?: string;
}

export default function Disclaimer({
  source = "データ出典: 未定(開発中)",
  delay = "データの遅延: 未定(開発中)",
}: DisclaimerProps) {
  return (
    <footer className="mt-auto border-t border-zinc-200 px-4 py-4 text-xs leading-relaxed text-zinc-500">
      <p>
        本サービスは情報・ツールの提供を目的としており、特定の銘柄の売買を勧めるものではありません。
        投資判断は利用者ご自身の責任で行ってください。
      </p>
      <p>
        掲載データの正確性・完全性は保証しません。{source}。{delay}。
      </p>
    </footer>
  );
}
