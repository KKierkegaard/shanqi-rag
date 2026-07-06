import { useIsDarkTheme } from '@/components/theme-provider';
import classNames from 'classnames';
import Markdown from 'react-markdown';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import {
  oneDark,
  oneLight,
} from 'react-syntax-highlighter/dist/esm/styles/prism';
import rehypeKatex from 'rehype-katex';
import rehypeRaw from 'rehype-raw';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';

import { preprocessLaTeX } from '@/utils/chat';
import 'katex/dist/katex.min.css';

interface ChunkMarkdownContentProps {
  children: string;
  className?: string;
}

const ChunkMarkdownContent = ({
  children,
  className,
}: ChunkMarkdownContentProps) => {
  const isDarkTheme = useIsDarkTheme();

  return (
    <Markdown
      remarkPlugins={[remarkGfm, remarkMath]}
      rehypePlugins={[rehypeRaw, rehypeKatex]}
      className={classNames('chunk-markdown-content', className)}
      components={
        {
          code(props: any) {
            const { children, className, ...rest } = props;
            const match = /language-(\w+)/.exec(className || '');
            return match ? (
              <SyntaxHighlighter
                {...rest}
                PreTag="div"
                language={match[1]}
                style={isDarkTheme ? oneDark : oneLight}
              >
                {String(children).replace(/\n$/, '')}
              </SyntaxHighlighter>
            ) : (
              <code
                {...rest}
                className={classNames(className, 'chunk-md-code-inline')}
              >
                {children}
              </code>
            );
          },
        } as any
      }
    >
      {preprocessLaTeX(children)}
    </Markdown>
  );
};

export default ChunkMarkdownContent;
