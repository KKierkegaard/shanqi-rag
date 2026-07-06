import { LlmModelType } from '@/constants/knowledge';
import { useComposeLlmOptionsByModelTypes } from '@/hooks/llm-hooks';
import { CheckIcon, ChevronDownIcon } from 'lucide-react';
import { forwardRef, memo, useCallback, useEffect, useMemo, useState } from 'react';
import { ControllerRenderProps } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { Popover, PopoverContent, PopoverTrigger } from '../ui/popover';
import { cn } from '@/lib/utils';

export interface NextInnerLLMSelectProps {
  id?: string;
  value?: string;
  onInitialValue?: (value: string, option: any) => void;
  onChange?: (value: string) => void;
  disabled?: boolean;
  filter?: string;
  showSpeech2TextModel?: boolean;
  field?: ControllerRenderProps;
}

const NextInnerLLMSelect = forwardRef<
  HTMLButtonElement,
  NextInnerLLMSelectProps
>(({
  value: propValue,
  disabled,
  filter,
  showSpeech2TextModel = false,
  onChange: externalOnChange,
  field,
}, ref) => {
  const { t } = useTranslation();
  const [isPopoverOpen, setIsPopoverOpen] = useState(false);
  const [internalValue, setInternalValue] = useState(field?.value ?? propValue ?? '');

  const currentValue = field?.value ?? propValue ?? internalValue;

  useEffect(() => {
    const newValue = field?.value ?? propValue ?? '';
    setInternalValue(newValue);
  }, [field?.value, propValue]);

  const ttsModel = useMemo(() => {
    return showSpeech2TextModel ? [LlmModelType.Speech2text] : [];
  }, [showSpeech2TextModel]);

  const modelTypes = useMemo(() => {
    if (filter === LlmModelType.Chat) {
      return [LlmModelType.Chat];
    } else if (filter === LlmModelType.Image2text) {
      return [LlmModelType.Image2text, ...ttsModel];
    } else {
      return [LlmModelType.Chat, LlmModelType.Image2text, ...ttsModel];
    }
  }, [filter, ttsModel]);

  const modelOptions = useComposeLlmOptionsByModelTypes(modelTypes);

  const handleOpenChange = useCallback((open: boolean) => {
    setIsPopoverOpen(open);
  }, []);

  const handleValueChange = useCallback((newValue: string) => {
    setInternalValue(newValue);
    setIsPopoverOpen(false);
    // Update form if field is provided
    if (field?.onChange) {
      field.onChange(newValue);
    }
    // Call external onChange if provided
    externalOnChange?.(newValue);
  }, [field, externalOnChange]);

  const selectedLabel = useMemo(() => {
    const found = modelOptions
      .flatMap((x) => x.options)
      .find((x) => x.value === currentValue);
    return found?.label || t('common.pleaseSelect');
  }, [modelOptions, currentValue, t]);

  return (
    <Popover open={isPopoverOpen} onOpenChange={handleOpenChange}>
      <PopoverTrigger asChild disabled={disabled}>
        <button
          ref={ref}
          type="button"
          disabled={disabled}
          className={cn(
            'flex h-8 w-full items-center bg-bg-input justify-between rounded-md border-0.5 border-border-button',
            'px-3 py-2 text-sm outline-none transition-colors text-text-secondary',
            'hover:text-text-primary hover:bg-border-button',
            'focus-visible:text-text-primary focus-visible:bg-border-button',
            'disabled:cursor-not-allowed disabled:opacity-50 [&>span]:line-clamp-1',
          )}
        >
          <span className="leading-none truncate">
            {currentValue ? selectedLabel : t('common.pleaseSelect')}
          </span>
          <ChevronDownIcon
            size={16}
            className="text-text-disabled shrink-0 ml-2"
            aria-hidden="true"
          />
        </button>
      </PopoverTrigger>
      <PopoverContent side={'bottom'} align="start" className="w-[360px] p-2">
        <div className="max-h-80 overflow-auto">
          {modelOptions.length === 0 ? (
            <div className="px-3 py-6 text-center text-sm text-text-secondary">
              {t('common.noDataFound')}
            </div>
          ) : (
            modelOptions.map((group) => (
              <div key={String(group.label)} className="py-1">
                <div className="px-2 py-1.5 text-xs font-medium text-text-secondary">
                  {group.label}
                </div>
                <div className="space-y-1">
                  {group.options.map((option: any) => (
                    <button
                      key={option.value}
                      type="button"
                      disabled={option.disabled}
                      className={cn(
                        'flex w-full items-center justify-between rounded px-2 py-2 text-left text-sm',
                        'text-text-secondary hover:bg-border-button hover:text-text-primary',
                        'disabled:cursor-not-allowed disabled:opacity-50',
                        currentValue === option.value &&
                          'bg-border-button text-text-primary',
                      )}
                      onClick={() => handleValueChange(option.value)}
                    >
                      <span className="truncate">{option.label}</span>
                      {currentValue === option.value && (
                        <CheckIcon className="ml-2 size-4 shrink-0" />
                      )}
                    </button>
                  ))}
                </div>
              </div>
            ))
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
});

NextInnerLLMSelect.displayName = 'LLMSelect';

export const NextLLMSelect = memo(NextInnerLLMSelect);
