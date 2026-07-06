import SvgIcon from '@/components/svg-icon';
import { useAuth } from '@/hooks/auth-hooks';
import {
  useLogin,
  useLoginChannels,
  useLoginWithChannel,
  useRegister,
} from '@/hooks/login-hooks';
import { rsaPsw } from '@/utils';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'umi';

import Spotlight from '@/components/spotlight';
import { Button, ButtonLoading } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from '@/components/ui/form';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { BgSvg } from './bg';
import FlipCard3D from './card';
import './index.less';

const Login = () => {
  const [title, setTitle] = useState('login');
  const navigate = useNavigate();
  const { login, loading: signLoading } = useLogin();
  const { register, loading: registerLoading } = useRegister();
  const { channels, loading: channelsLoading } = useLoginChannels();
  const { login: loginWithChannel, loading: loginWithChannelLoading } =
    useLoginWithChannel();
  const { t } = useTranslation('translation', { keyPrefix: 'login' });
  const [isLoginPage, setIsLoginPage] = useState(true);

  const loading =
    signLoading ||
    registerLoading ||
    channelsLoading ||
    loginWithChannelLoading;
  // Self-registration is disabled — only administrators can create accounts via the admin panel
  const registerEnabled = false;

  const { isLogin } = useAuth();
  useEffect(() => {
    if (isLogin) {
      navigate('/');
    }
  }, [isLogin, navigate]);

  const handleLoginWithChannel = async (channel: string) => {
    await loginWithChannel(channel);
  };

  const changeTitle = () => {
    setIsLoginPage(title !== 'login');
    if (title === 'login' && !registerEnabled) {
      return;
    }

    setTimeout(() => {
      setTitle(title === 'login' ? 'register' : 'login');
    }, 200);
    // setTitle((title) => (title === 'login' ? 'register' : 'login'));
  };

  const FormSchema = z
    .object({
      nickname: z.string().optional(),
      email: z
        .string()
        .email()
        .min(1, { message: t('emailPlaceholder') }),
      password: z.string().min(1, { message: t('passwordPlaceholder') }),
      remember: z.boolean().optional(),
    })
    .superRefine((data, ctx) => {
      if (title === 'register' && !data.nickname) {
        ctx.addIssue({
          path: ['nickname'],
          message: 'nicknamePlaceholder',
          code: z.ZodIssueCode.custom,
        });
      }
    });
  const form = useForm({
    defaultValues: {
      nickname: '',
      email: '',
      password: '',
      confirmPassword: '',
      remember: false,
    },
    resolver: zodResolver(FormSchema),
  });

  const onCheck = async (params) => {
    try {
      // const params = await form.validateFields();

      const rsaPassWord = rsaPsw(params.password) as string;

      if (title === 'login') {
        const code = await login({
          email: `${params.email}`.trim(),
          password: rsaPassWord,
        });
        if (code === 0) {
          navigate('/');
        }
      } else {
        const code = await register({
          nickname: params.nickname,
          email: params.email,
          password: rsaPassWord,
        });
        if (code === 0) {
          setTitle('login');
        }
      }
    } catch (errorInfo) {
      console.log('Failed:', errorInfo);
    }
  };

  return (
    <>
      <div className="relative min-h-screen overflow-hidden bg-[#eef6fb] text-[#172b36]">
        <Spotlight opcity={0.16} coverage={58} color={'rgb(0, 190, 180)'} />
        <Spotlight
          opcity={0.1}
          coverage={16}
          X={'12%'}
          Y={'8%'}
          color={'rgb(0, 190, 180)'}
        />
        <Spotlight
          opcity={0.1}
          coverage={14}
          X={'88%'}
          Y={'8%'}
          color={'rgb(81, 147, 255)'}
        />
        <BgSvg />
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_18%_20%,rgba(0,190,180,0.14),transparent_30%),radial-gradient(circle_at_82%_72%,rgba(50,104,255,0.12),transparent_34%),linear-gradient(135deg,rgba(255,255,255,0.88),rgba(240,248,252,0.58)_48%,rgba(225,238,248,0.88))]" />
        <div className="login-ambient login-ambient-one" />
        <div className="login-ambient login-ambient-two" />
        <div className="login-scan" />
        <main className="relative z-10 mx-auto flex min-h-screen w-full max-w-7xl flex-col px-5 py-6 sm:px-8 lg:px-10">
          <section className="grid flex-1 items-center gap-10 py-8 lg:grid-cols-[1fr_0.88fr] lg:py-10">
            <aside className="relative hidden min-h-[520px] items-center lg:flex">
              <div className="login-orbit" />
              <div className="login-orbit login-orbit-delay" />
              <div className="relative">
                <div className="login-title-glow mb-8 inline-flex items-center gap-5">
                  <img src="/logo.svg" alt="logo" className="size-20" />
                  <h2 className="max-w-[620px] text-[64px] font-semibold leading-[1.08] tracking-normal text-[#102a35]">
                    陕汽研发智能交互系统
                  </h2>
                </div>
                <div className="login-pulse-line" />
              </div>
            </aside>

            <FlipCard3D isLoginPage={isLoginPage}>
              <div className="w-full max-w-[540px] lg:ml-auto">
                <div className="mb-6 flex justify-center lg:hidden">
                  <div className="login-title-glow flex items-center gap-4">
                    <img src="/logo.svg" alt="logo" className="size-14" />
                    <h2 className="text-2xl font-semibold text-[#102a35]">
                      陕汽研发智能交互系统
                    </h2>
                  </div>
                </div>
                <div className="login-form-card w-full rounded-2xl border border-[#d8e7ee] bg-white/95 pt-10 pb-4 pl-8 pr-8 shadow-[0_24px_70px_rgba(31,73,92,0.16)] backdrop-blur-xl sm:pl-10 sm:pr-10">
                  <Form {...form}>
                    <form
                      className="flex flex-col gap-6 text-[#172b36]"
                      onSubmit={form.handleSubmit((data) => onCheck(data))}
                    >
                      <FormField
                        control={form.control}
                        name="email"
                        render={({ field }) => (
                          <FormItem>
                            <FormLabel required>{t('emailLabel')}</FormLabel>
                            <FormControl>
                              <Input
                                className="h-11 rounded-xl border-[#cbdde7] bg-[#f8fbfd] text-[#172b36] placeholder:text-[#8aa0ad]"
                                placeholder={t('emailPlaceholder')}
                                autoComplete="email"
                                {...field}
                              />
                            </FormControl>
                            <FormMessage />
                          </FormItem>
                        )}
                      />
                      {title === 'register' && (
                        <FormField
                          control={form.control}
                          name="nickname"
                          render={({ field }) => (
                            <FormItem>
                              <FormLabel required>
                                {t('nicknameLabel')}
                              </FormLabel>
                              <FormControl>
                                <Input
                                  className="h-11 rounded-xl border-[#cbdde7] bg-[#f8fbfd] text-[#172b36] placeholder:text-[#8aa0ad]"
                                  placeholder={t('nicknamePlaceholder')}
                                  autoComplete="username"
                                  {...field}
                                />
                              </FormControl>
                              <FormMessage />
                            </FormItem>
                          )}
                        />
                      )}

                      <FormField
                        control={form.control}
                        name="password"
                        render={({ field }) => (
                          <FormItem>
                            <FormLabel required>{t('passwordLabel')}</FormLabel>
                            <FormControl>
                              <div className="relative">
                                <Input
                                  className="h-11 rounded-xl border-[#cbdde7] bg-[#f8fbfd] text-[#172b36] placeholder:text-[#8aa0ad]"
                                  type={'password'}
                                  placeholder={t('passwordPlaceholder')}
                                  autoComplete={
                                    title === 'login'
                                      ? 'current-password'
                                      : 'new-password'
                                  }
                                  {...field}
                                />
                              </div>
                            </FormControl>
                            <FormMessage />
                          </FormItem>
                        )}
                      />

                      {title === 'login' && (
                        <FormField
                          control={form.control}
                          name="remember"
                          render={({ field }) => (
                            <FormItem>
                              <FormControl>
                                <div className="flex items-center gap-2">
                                  <Checkbox
                                    checked={field.value}
                                    onCheckedChange={(checked) => {
                                      field.onChange(checked);
                                    }}
                                  />
                                  <FormLabel
                                    className={cn('hover:text-[#172b36]', {
                                      'text-[#78909c]': !field.value,
                                      'text-[#172b36]': field.value,
                                    })}
                                  >
                                    {t('rememberMe')}
                                  </FormLabel>
                                </div>
                              </FormControl>
                              <FormMessage />
                            </FormItem>
                          )}
                        />
                      )}
                      <ButtonLoading
                        type="submit"
                        loading={loading}
                        className="h-11 rounded-xl bg-metallic-gradient border-b-[#00BEB4] border-b-2 hover:bg-metallic-gradient hover:border-b-[#02bcdd] w-full mt-4 mb-5 font-medium"
                      >
                        {title === 'login' ? t('login') : t('continue')}
                      </ButtonLoading>
                      {title === 'login' && channels && channels.length > 0 && (
                        <div className="mt-3 rounded-xl border border-[#d8e7ee] bg-[#f8fbfd] p-3">
                          {channels.map((item) => (
                            <Button
                              variant={'transparent'}
                              key={item.channel}
                              onClick={() =>
                                handleLoginWithChannel(item.channel)
                              }
                              style={{ marginTop: 10 }}
                            >
                              <div className="flex items-center">
                                <SvgIcon
                                  name={item.icon || 'sso'}
                                  width={20}
                                  height={20}
                                  style={{ marginRight: 5 }}
                                />
                                使用 {item.display_name} 登录
                              </div>
                            </Button>
                          ))}
                        </div>
                      )}
                    </form>
                  </Form>

                  {title === 'login' && registerEnabled && (
                    <div className="mt-8 text-right">
                      <p className="text-text-disabled text-sm">
                        {t('signInTip')}
                        <Button
                          variant={'transparent'}
                          onClick={changeTitle}
                          className="text-accent-primary/90 hover:text-accent-primary hover:bg-transparent font-medium border-none transition-colors duration-200"
                        >
                          {t('signUp')}
                        </Button>
                      </p>
                    </div>
                  )}
                  {title === 'register' && (
                    <div className="mt-8 text-right">
                      <p className="text-text-disabled text-sm">
                        {t('signUpTip')}
                        <Button
                          variant={'transparent'}
                          onClick={changeTitle}
                          className="text-accent-primary/90 hover:text-accent-primary hover:bg-transparent font-medium border-none transition-colors duration-200"
                        >
                          {t('login')}
                        </Button>
                      </p>
                    </div>
                  )}
                </div>
              </div>
            </FlipCard3D>
          </section>
        </main>
      </div>
    </>
  );
};

export default Login;
