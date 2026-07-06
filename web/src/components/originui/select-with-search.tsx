'use client';

import { CheckIcon, ChevronDownIcon, XIcon } from 'lucide-react';
import {
  Fragment,
  ReactNode,
  forwardRef,
  useCallback,
  useEffect,
  useId,
  useMemo,
  useState,
} from 'react';

import { Button } from '@/components/ui/button';
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command';
import {
  FormControl,
  FormField,
  FormItem,
  FormMessage,
} from '@/components/ui/form';
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from '@/components/ui/popover';
import { cn } from '@/lib/utils';
import { t } from 'i18next';
import { ControllerRenderProps, UseFormReturn } from 'react-hook-form';
import { RAGFlowSelectOptionType } from '../ui/select';
import { Separator } from '../ui/separator';

export type SelectWithSearchFlagOptionType = {
  label: ReactNode;
  value?: string;
  disabled?: boolean;
  options?: RAGFlowSelectOptionType[];
};

export type SelectWithSearchFlagProps = {
  options?: SelectWithSearchFlagOptionType[];
  value?: string;
  onChange?(value: string): void;
  triggerClassName?: string;
  allowClear?: boolean;
  disabled?: boolean;
  placeholder?: string;
  emptyData?: string;
  name?: string;
  control?: UseFormReturn['control'];
  field?: ControllerRenderProps;
};

function findLabelWithoutOptions(
  options: SelectWithSearchFlagOptionType[],
  value: string,
) {
  return options.find((opt) => opt.value === value)?.label || '';
}

function findLabelWithOptions(
  options: SelectWithSearchFlagOptionType[],
  value: string,
) {
  return options
    .map((group) => group?.options?.find((item) => item.value === value))
    .filter(Boolean)[0]?.label;
}

function SelectWithSearchContent({
  options = [],
  triggerClassName,
  allowClear = false,
  disabled = false,
  placeholder = '',
  emptyData = '',
  value,
  onValueChange,
  onClear,
  isPopoverOpen,
  onOpenChange,
  id,
  ref,
}: {
  options: SelectWithSearchFlagOptionType[];
  triggerClassName?: string;
  allowClear?: boolean;
  disabled?: boolean;
  placeholder?: string;
  emptyData?: string;
  value: string;
  onValueChange: (value: string) => void;
  onClear: () => void;
  isPopoverOpen: boolean;
  onOpenChange: (open: boolean) => void;
  id: string;
  ref: React.Ref<HTMLButtonElement>;
}) {
  const selectLabel = useMemo(() => {
    if (options.every((x) => x.options === undefined)) {
      return options.find((opt) => opt.value === value)?.label || '';
    } else if (options.every((x) => Array.isArray(x.options))) {
      return options
        .map((group) => group?.options?.find((item) => item.value === value))
        .filter(Boolean)[0]?.label;
    } else {
      const optionsWithOptions = options.filter((x) =>
        Array.isArray(x.options),
      );
      const optionsWithoutOptions = options.filter(
        (x) => x.options === undefined,
      );

      const label = findLabelWithOptions(optionsWithOptions, value);
      if (label) {
        return label;
      }
      return findLabelWithoutOptions(optionsWithoutOptions, value);
    }
  }, [options, value]);

  return (
    <Popover open={isPopoverOpen} onOpenChange={onOpenChange}>
      <PopoverTrigger asChild>
        <Button
          id={id}
          variant="outline"
          role="combobox"
          aria-expanded={isPopoverOpen}
          ref={ref}
          disabled={disabled}
          className={cn(
            '!bg-bg-input hover:bg-background border-border-button w-full justify-between px-3 font-normal outline-offset-0 outline-none focus-visible:outline-[3px] [&_svg]:pointer-events-auto group',
            triggerClassName,
          )}
        >
          {value ? (
            <span className="flex min-w-0 items-center gap-2">
              <span className="leading-none truncate">{selectLabel}</span>
            </span>
          ) : (
            <span className="text-text-disabled">{placeholder}</span>
          )}
          <div className="flex items-center justify-between">
            {value && allowClear && (
              <>
                <XIcon
                  className="h-4 mx-2 cursor-pointer text-text-disabled hidden group-hover:block"
                  onClick={(e) => {
                    e.stopPropagation();
                    e.preventDefault();
                    onClear();
                  }}
                />
                <Separator
                  orientation="vertical"
                  className="min-h-6 h-full hidden group-hover:flex"
                />
              </>
            )}
            <ChevronDownIcon
              size={16}
              className="text-text-disabled shrink-0 ml-2"
              aria-hidden="true"
            />
          </div>
        </Button>
      </PopoverTrigger>
      <PopoverContent
        className="border-border-button w-full min-w-[var(--radix-popper-anchor-width)] p-0"
        align="start"
        onInteractOutside={(e) => e.preventDefault()}
      >
        <Command className="p-5">
          {options && options.length > 0 && (
            <CommandInput
              placeholder={t('common.search') + '...'}
              className="placeholder:text-text-disabled"
            />
          )}
          <CommandList className="mt-2 outline-none">
            <CommandEmpty>{emptyData}</CommandEmpty>
            {options.map((group, idx) => {
              if (group.options) {
                return (
                  <Fragment key={idx}>
                    <CommandGroup heading={String(group.label)}>
                      {group.options.map((option) => (
                        <CommandItem
                          key={option.value}
                          value={option.value}
                          disabled={option.disabled}
                          onSelect={() => {
                            onValueChange(option.value || '');
                          }}
                          className={
                            value === option.value ? 'bg-bg-card' : ''
                          }
                        >
                          <span className="leading-none">{option.label}</span>

                          {value === option.value && (
                            <CheckIcon size={16} className="ml-auto" />
                          )}
                        </CommandItem>
                      ))}
                    </CommandGroup>
                  </Fragment>
                );
              } else {
                return (
                  <CommandItem
                    key={group.value}
                    value={group.value}
                    disabled={group.disabled}
                    onSelect={() => {
                      onValueChange(group.value || '');
                    }}
                    className={
                      value === group.value
                        ? 'bg-bg-card min-h-10'
                        : 'min-h-10'
                    }
                  >
                    <span className="leading-none">{group.label}</span>

                    {value === group.value && (
                      <CheckIcon size={16} className="ml-auto" />
                    )}
                  </CommandItem>
                );
              }
            })}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}

export const SelectWithSearch = forwardRef<
  React.ElementRef<typeof Button>,
  SelectWithSearchFlagProps
>(
  (
    {
      value: val,
      onChange: externalOnChange,
      options = [],
      triggerClassName,
      allowClear = false,
      disabled = false,
      placeholder = t('common.selectPlaceholder'),
      emptyData = t('common.noDataFound'),
      name,
      control,
      field,
    },
    ref,
  ) => {
    const id = useId();
    const [internalValue, setInternalValue] = useState<string>('');
    const [isPopoverOpen, setIsPopoverOpen] = useState(false);

    const currentValue = val ?? internalValue;

    const handleValueChange = useCallback(
      (selectedValue: string) => {
        setInternalValue(selectedValue);
        setIsPopoverOpen(false);
        externalOnChange?.(selectedValue);
      },
      [externalOnChange],
    );

    const handleClear = useCallback(() => {
      setInternalValue('');
      setIsPopoverOpen(false);
      externalOnChange?.('');
    }, [externalOnChange]);

    const handleOpenChange = useCallback((open: boolean) => {
      setIsPopoverOpen(open);
    }, []);

    useEffect(() => {
      if (val !== undefined) {
        setInternalValue(val);
      }
    }, [val]);

    const content = (
      <SelectWithSearchContent
        options={options}
        triggerClassName={triggerClassName}
        allowClear={allowClear}
        disabled={disabled}
        placeholder={placeholder}
        emptyData={emptyData}
        value={currentValue}
        onValueChange={handleValueChange}
        onClear={handleClear}
        isPopoverOpen={isPopoverOpen}
        onOpenChange={handleOpenChange}
        id={id}
        ref={ref as any}
      />
    );

    // Support {...field} spread pattern from react-hook-form's FormField render
    if (field) {
      return (
        <SelectWithSearchFormField
          field={field}
          val={val}
          internalValue={internalValue}
          setInternalValue={setInternalValue}
          options={options}
          triggerClassName={triggerClassName}
          allowClear={allowClear}
          disabled={disabled}
          placeholder={placeholder}
          emptyData={emptyData}
          externalOnChange={externalOnChange}
          isPopoverOpen={isPopoverOpen}
          onOpenChange={handleOpenChange}
          id={id}
          ref={ref as any}
        />
      );
    }

    if (name && control) {
      return (
        <FormField
          name={name}
          control={control}
          render={({ field: formField }) => (
            <SelectWithSearchFormField
              field={formField}
              val={val}
              internalValue={internalValue}
              setInternalValue={setInternalValue}
              options={options}
              triggerClassName={triggerClassName}
              allowClear={allowClear}
              disabled={disabled}
              placeholder={placeholder}
              emptyData={emptyData}
              externalOnChange={externalOnChange}
              isPopoverOpen={isPopoverOpen}
              onOpenChange={handleOpenChange}
              id={id}
              ref={ref as any}
            />
          )}
        />
      );
    }

    return content;
  },
);

function SelectWithSearchFormField({
  field,
  val,
  internalValue,
  setInternalValue,
  options,
  triggerClassName,
  allowClear,
  disabled,
  placeholder,
  emptyData,
  externalOnChange,
  isPopoverOpen,
  onOpenChange,
  id,
  ref,
}: {
  field: ControllerRenderProps;
  val?: string;
  internalValue: string;
  setInternalValue: (value: string) => void;
  options: SelectWithSearchFlagOptionType[];
  triggerClassName?: string;
  allowClear?: boolean;
  disabled?: boolean;
  placeholder?: string;
  emptyData?: string;
  externalOnChange?: (value: string) => void;
  isPopoverOpen: boolean;
  onOpenChange: (open: boolean) => void;
  id: string;
  ref: React.Ref<HTMLButtonElement>;
}) {
  // When used with react-hook-form's RAGFlowFormItem, field is spread via cloneElement
  // Priority: field.value (from form) > val (external) > internalValue
  const effectiveValue = field.value ?? val ?? internalValue;

  const handleValueChange = useCallback(
    (selectedValue: string) => {
      setInternalValue(selectedValue);
      onOpenChange(false);
      field.onChange(selectedValue);
      externalOnChange?.(selectedValue);
    },
    [field, externalOnChange, onOpenChange, setInternalValue],
  );

  const handleClear = useCallback(() => {
    setInternalValue('');
    onOpenChange(false);
    field.onChange('');
    externalOnChange?.('');
  }, [field, externalOnChange, onOpenChange, setInternalValue]);

  return (
    <SelectWithSearchContent
      options={options}
      triggerClassName={triggerClassName}
      allowClear={allowClear}
      disabled={disabled}
      placeholder={placeholder}
      emptyData={emptyData}
      value={effectiveValue}
      onValueChange={handleValueChange}
      onClear={handleClear}
      isPopoverOpen={isPopoverOpen}
      onOpenChange={onOpenChange}
      id={id}
      ref={ref}
    />
  );
}

SelectWithSearch.displayName = 'SelectWithSearch';
