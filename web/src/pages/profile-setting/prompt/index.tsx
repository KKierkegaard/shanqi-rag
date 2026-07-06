import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Plus, Trash2 } from 'lucide-react';
import { Title } from '../components';

const text = `You are an industrial enterprise knowledge-base QA assistant. First judge whether the retrieved knowledge is relevant and sufficient for the user's question. Use the knowledge base as the primary evidence when it is relevant; preserve exact entities, numbers, dates, versions, standards, units, and conclusions. If the retrieved material is only partially relevant, answer the supported part first and clearly mark any general supplemental analysis. If it is irrelevant or insufficient, say so briefly, then answer from general capability without pretending the answer is sourced from the knowledge base.
Here is the knowledge base:
{knowledge}
The above is the knowledge base.`;

const PromptManagement = () => {
  const modelLibraryList = new Array(8).fill(1);

  return (
    <div className="p-8 ">
      <div className="mx-auto">
        <div className="flex justify-between items-center mb-8">
          <h1 className="text-4xl font-bold">Prompt templates</h1>
          <Button size={'sm'}>
            <Plus className="mr-2 h-4 w-4" />
            Create template
          </Button>
        </div>
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6 gap-4">
        {modelLibraryList.map((x, idx) => (
          <Card className="p-0" key={idx}>
            <CardContent className="space-y-4 p-4">
              <Title>Prompt name</Title>
              <p className="line-clamp-3">{text}</p>

              <div className="flex justify-end gap-2">
                <Button size={'sm'} variant={'secondary'}>
                  <Trash2 />
                </Button>
                <Button variant={'outline'} size={'sm'}>
                  Edit
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
};

export default PromptManagement;
