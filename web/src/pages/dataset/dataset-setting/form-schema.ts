import { z } from 'zod';

export const formSchema = z.object({
  name: z.string().min(1, {
    message: 'Name is required',
  }),
  description: z.string().optional(),
  avatar: z.any().nullish(),
  permission: z.string().optional(),
  parser_id: z.string(),
  embd_id: z.string(),
  parser_config: z.object({
    chunk_token_num: z.number(),
    delimiter: z.string().optional(),
    layout_recognize: z.string().optional(),
    overlapped_percent: z.number().optional(),
    auto_keywords: z.number().optional(),
    auto_questions: z.number().optional(),
    graphrag: z.object({
      use_graphrag: z.boolean().optional(),
      entity_types: z.array(z.string()).optional(),
      method: z.string().optional(),
      resolution: z.boolean().optional(),
      community: z.boolean().optional(),
    }).optional(),
  }),
});

export const pipelineFormSchema = z.object({
  pipeline_id: z.string().optional(),
  set_default: z.boolean().optional(),
  file_filter: z.string().optional(),
});

// export const linkPiplineFormSchema = pipelineFormSchema.pick({
//   pipeline_id: true,
//   file_filter: true,
// });
// export const editPiplineFormSchema = pipelineFormSchema.pick({
//   set_default: true,
//   file_filter: true,
// });
