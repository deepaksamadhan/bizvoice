import type { InputHTMLAttributes } from "react";

export function Input({
  className = "",
  ...props
}: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={`h-9 w-full rounded-[6px] border border-line bg-white px-3 text-sm text-text outline-none placeholder:text-text-soft focus:border-line-strong ${className}`}
      {...props}
    />
  );
}
