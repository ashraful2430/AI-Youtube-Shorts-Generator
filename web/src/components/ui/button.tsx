import * as React from "react"
import { Slot } from "@radix-ui/react-slot"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "@/lib/utils"

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-sm font-medium transition-[background-color,border-color,box-shadow,transform] duration-150 active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50 disabled:active:scale-100 cursor-pointer disabled:cursor-not-allowed",
  {
    variants: {
      variant: {
        primary:
          "bg-violet text-white border border-violet shadow-[0_0_0_0_rgba(121,87,232,0)] hover:bg-[#6a46d6] hover:shadow-[0_4px_18px_rgba(121,87,232,0.35)]",
        secondary: "bg-transparent text-ink border border-line hover:border-violet hover:bg-panel-raised",
        ghost: "bg-transparent text-dim border border-transparent hover:bg-panel-raised hover:text-ink",
        pill: "bg-transparent text-dim border border-line rounded-full hover:bg-panel-raised hover:text-ink",
        danger: "bg-transparent text-coral border border-line hover:border-coral hover:bg-panel-raised",
      },
      size: {
        sm: "h-8 px-3 text-xs",
        md: "h-10 px-4",
        lg: "h-11 px-5 text-base",
        icon: "h-9 w-9 p-0",
      },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
)

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild, ...props }, ref) => {
    const Comp = asChild ? Slot : "button"
    return <Comp ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />
  },
)
Button.displayName = "Button"
