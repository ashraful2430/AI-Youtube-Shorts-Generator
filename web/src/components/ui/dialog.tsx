import * as React from "react"
import * as DialogPrimitive from "@radix-ui/react-dialog"
import { ArrowLeft, X } from "lucide-react"
import { cn } from "@/lib/utils"

export const Dialog = DialogPrimitive.Root
export const DialogTrigger = DialogPrimitive.Trigger

const Overlay = React.forwardRef<
  React.ComponentRef<typeof DialogPrimitive.Overlay>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Overlay>
>(({ className, ...props }, ref) => (
  <DialogPrimitive.Overlay
    ref={ref}
    className={cn("anim-overlay fixed inset-0 z-50 bg-black/60", className)}
    {...props}
  />
))

/** Centered modal — confirmations and small forms. */
export const DialogContent = React.forwardRef<
  React.ComponentRef<typeof DialogPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content> & { title: string }
>(({ className, children, title, ...props }, ref) => (
  <DialogPrimitive.Portal>
    <Overlay />
    <DialogPrimitive.Content
      ref={ref}
      className={cn(
        "anim-popover fixed left-1/2 top-1/2 z-50 w-[min(92vw,480px)] -translate-x-1/2 -translate-y-1/2",
        "rounded-2xl border border-line bg-panel p-6 shadow-xl focus:outline-none",
        className,
      )}
      {...props}
    >
      <div className="mb-4 flex items-center justify-between gap-4">
        <DialogPrimitive.Title className="text-lg font-semibold text-ink">{title}</DialogPrimitive.Title>
        <DialogPrimitive.Close className="rounded-md p-1 text-dim hover:bg-panel-raised hover:text-ink">
          <X className="size-4" />
        </DialogPrimitive.Close>
      </div>
      {children}
    </DialogPrimitive.Content>
  </DialogPrimitive.Portal>
))

/** Side drawer — settings, campaign details, history. Slides in from the right, Escape/overlay-click to close. */
export const Drawer = DialogPrimitive.Root
export const DrawerTrigger = DialogPrimitive.Trigger
export const DrawerContent = React.forwardRef<
  React.ComponentRef<typeof DialogPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content> & { title: string; onBack?: () => void }
>(({ className, children, title, onBack, ...props }, ref) => (
  <DialogPrimitive.Portal>
    <Overlay />
    <DialogPrimitive.Content
      ref={ref}
      className={cn(
        "anim-drawer fixed right-0 top-0 z-50 flex h-full w-[min(92vw,460px)] flex-col",
        "border-l border-line bg-panel shadow-xl focus:outline-none",
        className,
      )}
      {...props}
    >
      <div className="flex shrink-0 items-center gap-3 border-b border-line px-6 py-5">
        {onBack && (
          <button
            type="button"
            onClick={onBack}
            aria-label="Back"
            className="-ml-1 rounded-md p-1 text-dim hover:bg-panel-raised hover:text-ink"
          >
            <ArrowLeft className="size-4" />
          </button>
        )}
        <DialogPrimitive.Title className="min-w-0 flex-1 truncate text-lg font-semibold text-ink">
          {title}
        </DialogPrimitive.Title>
        <DialogPrimitive.Close
          className="shrink-0 rounded-md p-1 text-dim hover:bg-panel-raised hover:text-ink"
          aria-label="Close panel"
        >
          <X className="size-4" />
        </DialogPrimitive.Close>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-6">{children}</div>
    </DialogPrimitive.Content>
  </DialogPrimitive.Portal>
))
