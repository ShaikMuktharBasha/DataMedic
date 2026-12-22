import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import type { ComponentProps, ReactNode } from "react";
import { Activity, FileQuestion, LoaderCircle } from "lucide-react";

const buttonVariants = cva("button", { variants: { variant: { default: "button-primary", outline: "button-outline", ghost: "button-ghost", danger: "button-danger" }, size: { default: "", icon: "button-icon", sm: "button-sm" } }, defaultVariants: {variant: "default", size: "default"} });

export function Button({className, variant, size, asChild, ...props}: ComponentProps<"button"> & VariantProps<typeof buttonVariants> & {asChild?: boolean}) {
  const Comp = asChild ? Slot : "button";
  return <Comp className={twMerge(clsx(buttonVariants({variant, size}), className))} {...props}/>;
}
export function Brand() {
  return <span className="brand"><span className="brand-icon"><Activity size={20} strokeWidth={2.5}/></span><span>DataMedic</span></span>;
}
export function Panel({title, description, action, children, className = ""}: {title?: string; description?: string; action?: ReactNode; children: ReactNode; className?: string}) {
  return <section className={"panel " + className}>{(title || action) && <div className="panel-head"><div>{title && <h2>{title}</h2>}{description && <p>{description}</p>}</div>{action}</div>}{children}</section>;
}
export function Empty({title, children}: {title: string; children?: ReactNode}) {
  return <div className="empty"><FileQuestion size={26}/><strong>{title}</strong>{children && <p>{children}</p>}</div>;
}
export function Busy({label}: {label: string}) {
  return <div className="busy" role="status"><LoaderCircle size={17} className="animate-spin"/>{label}</div>;
}
export function Skeleton() {
  return <div role="status" aria-label="Loading dataset"><div className="metric-grid">{[0,1,2,3].map(i => <div key={i} className="skeleton" />)}</div><div className="overview-grid">{[0,1].map(i => <div key={i} className="skeleton tall" />)}</div></div>;
}
export function Tag({children, tone = "neutral"}: {children: ReactNode; tone?: string}) {
  return <span className={"tag tag-" + tone}>{children}</span>;
}
