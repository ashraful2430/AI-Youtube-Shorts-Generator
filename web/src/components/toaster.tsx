import { Toaster as Sonner } from "sonner"

export function Toaster() {
  return (
    <Sonner
      theme="dark"
      position="bottom-center"
      toastOptions={{
        style: {
          background: "#1b1c25",
          border: "1px solid #30313e",
          color: "#f1f0f5",
        },
      }}
    />
  )
}
