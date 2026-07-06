import { api_host } from '@/utils/api';
import classNames from 'classnames';
import { useState } from 'react';
import { Popover, PopoverContent, PopoverTrigger } from '../ui/popover';
import { Dialog, DialogContent } from '../ui/dialog';
import { X, ZoomIn, ZoomOut } from 'lucide-react';

interface IImage {
  id: string;
  className: string;
  onClick?(): void;
}

const Image = ({ id, className, ...props }: IImage) => {
  return (
    <img
      {...props}
      src={`${api_host}/document/image/${id}`}
      alt=""
      className={classNames('max-w-[45vw] max-h-[40wh] block', className)}
    />
  );
};

export default Image;

export const ImageWithPopover = ({ id }: { id: string }) => {
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [scale, setScale] = useState(1);

  const handleImageClick = () => {
    setIsModalOpen(true);
    setScale(1);
  };

  const handleZoomIn = () => {
    setScale((prev) => Math.min(prev + 0.25, 3));
  };

  const handleZoomOut = () => {
    setScale((prev) => Math.max(prev - 0.25, 0.5));
  };

  return (
    <>
      <Popover>
        <PopoverTrigger>
          <Image 
            id={id} 
            className="max-h-[100px] inline-block cursor-pointer hover:opacity-80 transition-opacity"
            onClick={handleImageClick}
          />
        </PopoverTrigger>
        <PopoverContent>
          <div className="text-xs text-text-secondary">
            点击图片查看大图
          </div>
        </PopoverContent>
      </Popover>

      <Dialog open={isModalOpen} onOpenChange={setIsModalOpen}>
        <DialogContent className="max-w-[90vw] max-h-[90vh] p-0 overflow-hidden">
          <div className="relative w-full h-full bg-black/90">
            {/* 控制按钮 */}
            <div className="absolute top-4 right-4 z-10 flex gap-2">
              <button
                type="button"
                onClick={handleZoomOut}
                className="p-2 bg-white/10 hover:bg-white/20 rounded-md transition-colors"
                title="缩小"
              >
                <ZoomOut className="w-5 h-5 text-white" />
              </button>
              <button
                type="button"
                onClick={handleZoomIn}
                className="p-2 bg-white/10 hover:bg-white/20 rounded-md transition-colors"
                title="放大"
              >
                <ZoomIn className="w-5 h-5 text-white" />
              </button>
              <button
                type="button"
                onClick={() => setIsModalOpen(false)}
                className="p-2 bg-white/10 hover:bg-white/20 rounded-md transition-colors"
                title="关闭"
              >
                <X className="w-5 h-5 text-white" />
              </button>
            </div>

            {/* 缩放比例显示 */}
            <div className="absolute top-4 left-4 z-10 px-3 py-1 bg-white/10 rounded-md">
              <span className="text-white text-sm">{Math.round(scale * 100)}%</span>
            </div>

            {/* 图片容器 */}
            <div className="w-full h-[90vh] flex items-center justify-center overflow-auto p-8">
              <img
                src={`${api_host}/document/image/${id}`}
                alt=""
                style={{
                  transform: `scale(${scale})`,
                  transition: 'transform 0.2s ease-in-out',
                }}
                className="max-w-full max-h-full object-contain"
              />
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
};
