import { Review } from "@/components/review";

export default async function Page({ params }: PageProps<"/app/documents/[id]">) {
  const { id } = await params;
  return <Review key={id} id={id} />;
}
