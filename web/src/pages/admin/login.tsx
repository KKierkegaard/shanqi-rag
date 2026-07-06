import { type AxiosResponseHeaders } from 'axios';
import { useEffect, useId } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'umi';

import { useMutation } from '@tanstack/react-query';

import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';

import Spotlight from '@/components/spotlight';
import { ButtonLoading } from '@/components/ui/button';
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
import { Authorization } from '@/constants/authorization';

import { useAuth } from '@/hooks/auth-hooks';
import { cn } from '@/lib/utils';
import { Routes } from '@/routes';
import { rsaPsw } from '@/utils';
import authorizationUtil from '@/utils/authorization-util';

import { login } from '@/services/admin-service';

import { BgSvg } from '../login-next/bg';
import FlipCard3D from '../login-next/card';
import '../login-next/index.less';

function AdminLogin() {
  const navigate = useNavigate();
  const { t } = useTranslation('translation', { keyPrefix: 'login' });
  const { isLogin } = useAuth();

  const loginMutation = useMutation({
    mutationKey: ['adminLogin'],
    mutationFn: async (params: { email: string; password: string }) => {
      const rsaPassWord = rsaPsw(params.password) as string;
      return await login({
        email: params.email,
        password: rsaPassWord,
      });
    },
    onSuccess: (request) => {
      const { data: req, headers } = request;

      if (req?.code === 0) {
        const authorization = (headers as AxiosResponseHeaders)?.get(
          Authorization,
        );
        const token = req.data.access_token;

        const userInfo = {
          avatar: req.data.avatar,
          name: req.data.nickname,
          email: req.data.email,
        };

        authorizationUtil.setItems({
          Authorization: authorization as string,
          Token: token,
          userInfo: JSON.stringify(userInfo),
        });

        navigate('/admin/services');
      }
    },
    onError: (error) => {
      console.log('Failed:', error);
    },
    retry: false,
  });

  const loading = loginMutation.isPending;

  useEffect(() => {
    if (isLogin) {
      navigate(Routes.AdminServices);
    }
  }, [isLogin, navigate]);

  const FormSchema = z.object({
    email: z
      .string()
      .email()
      .min(1, { message: t('emailPlaceholder') }),
    password: z.string().min(1, { message: t('passwordPlaceholder') }),
    remember: z.boolean().optional(),
  });

  const formId = useId();
  const form = useForm({
    defaultValues: {
      email: '',
      password: '',
      remember: false,
    },
    resolver: zodResolver(FormSchema),
  });

  return (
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

          <FlipCard3D isLoginPage>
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
                    id={formId}
                    className="flex flex-col gap-6 text-[#172b36]"
                    onSubmit={form.handleSubmit((data) =>
                      loginMutation.mutate(data),
                    )}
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

                    <FormField
                      control={form.control}
                      name="password"
                      render={({ field }) => (
                        <FormItem>
                          <FormLabel required>{t('passwordLabel')}</FormLabel>
                          <FormControl>
                            <Input
                              {...field}
                              className="h-11 rounded-xl border-[#cbdde7] bg-[#f8fbfd] text-[#172b36] placeholder:text-[#8aa0ad]"
                              type="password"
                              placeholder={t('passwordPlaceholder')}
                              autoComplete="current-password"
                            />
                          </FormControl>
                          <FormMessage />
                        </FormItem>
                      )}
                    />

                    <FormField
                      control={form.control}
                      name="remember"
                      render={({ field }) => (
                        <FormItem>
                          <FormControl>
                            <div className="flex items-center gap-2">
                              <Checkbox
                                checked={field.value}
                                onCheckedChange={field.onChange}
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

                    <ButtonLoading
                      form={formId}
                      type="submit"
                      loading={loading}
                      className="h-11 rounded-xl bg-metallic-gradient border-b-[#00BEB4] border-b-2 hover:bg-metallic-gradient hover:border-b-[#02bcdd] w-full mt-4 mb-5 font-medium"
                    >
                      {t('login')}
                    </ButtonLoading>
                  </form>
                </Form>
              </div>
            </div>
          </FlipCard3D>
        </section>
      </main>
    </div>
  );
}

export default AdminLogin;
